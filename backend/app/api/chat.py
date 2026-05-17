import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db, AsyncSessionLocal
from app.models.document import Document
from app.models.conversation import Conversation, Message
from app.services.ai_client import chat_stream
from app.services.rag import load_balanced_context, retrieve_multi
from app.schemas import ConversationCreateIn, ChatMessageIn

router = APIRouter(prefix="/chat", tags=["chat"])


SYSTEM_PROMPT = """你是一位耐心的课程辅导老师。请基于提供的课程资料回答学生的问题。
- 答案需准确、清晰、有条理
- 若资料中没有相关内容，请明确告知，不要编造
- 回答中可使用形如 [文档名 第X页] 的标注引用资料
- 当学生要求整理、总结多个文档或提炼知识点时，必须覆盖每一份提供的文档，并按文档或主题组织答案
"""


SUMMARY_INTENT_KEYWORDS = (
    "总结",
    "概括",
    "整理",
    "知识点",
    "复习",
    "梳理",
    "所有文档",
    "全部文档",
    "每个文档",
    "所有课件",
    "全部课件",
    "summarize",
    "summary",
    "key points",
    "all documents",
    "each document",
)


def _is_broad_summary_request(query: str, doc_count: int) -> bool:
    if doc_count <= 1:
        return False
    q = query.lower()
    return any(keyword in q for keyword in SUMMARY_INTENT_KEYWORDS)


def _format_context(sources: list[dict]) -> str:
    if not sources:
        return "（未检索到相关资料）"

    grouped: dict[tuple[int, str], list[dict]] = {}
    for source in sources:
        key = (source["doc_id"], source.get("doc_name", ""))
        grouped.setdefault(key, []).append(source)

    sections: list[str] = []
    for (_, doc_name), items in grouped.items():
        body = "\n\n".join(
            f"[第{s['page']}页] {s['content']}" for s in items
        )
        sections.append(f"### 文档：{doc_name}\n{body}")
    return "\n\n".join(sections)


@router.post("/conversations")
async def create_conversation(payload: ConversationCreateIn, db: AsyncSession = Depends(get_db)):
    if not payload.doc_ids:
        raise HTTPException(400, "doc_ids cannot be empty")

    docs = []
    for doc_id in payload.doc_ids:
        doc = await db.get(Document, doc_id)
        if not doc:
            raise HTTPException(404, f"Document {doc_id} not found")
        docs.append(doc)

    conv = Conversation(title=payload.title)
    conv.documents = docs
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return {
        "id": conv.id,
        "title": conv.title,
        "doc_ids": [d.id for d in conv.documents],
    }


@router.get("/conversations")
async def list_conversations(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Conversation).order_by(Conversation.created_at.desc()))
    convs = result.scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "doc_ids": [d.id for d in c.documents],
            "created_at": c.created_at.isoformat(),
        }
        for c in convs
    ]


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: int, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    await db.execute(
        Message.__table__.delete().where(Message.conversation_id == conv_id)
    )
    await db.delete(conv)
    await db.commit()
    return {"ok": True}


@router.get("/conversations/{conv_id}/messages")
async def list_messages(conv_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at.asc())
    )
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "sources": json.loads(m.sources_json or "[]"),
            "created_at": m.created_at.isoformat(),
        }
        for m in result.scalars().all()
    ]


@router.post("/conversations/{conv_id}/messages")
async def send_message(conv_id: int, payload: ChatMessageIn, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conv_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")

    doc_ids = [d.id for d in conv.documents]
    if not doc_ids:
        raise HTTPException(400, "Conversation has no associated documents")

    retrieval_query = payload.user_query_for_retrieval()
    if _is_broad_summary_request(retrieval_query, len(doc_ids)):
        sources = await load_balanced_context(db, doc_ids)
    else:
        context_k = min(max(len(doc_ids) * 3, 12), 60)
        sources = await retrieve_multi(
            db,
            doc_ids,
            retrieval_query,
            k=context_k,
            per_doc_k=3,
            ensure_doc_coverage=len(doc_ids) > 1,
        )
    context_text = _format_context(sources)

    history_res = await db.execute(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at.asc())
    )
    history_msgs = [
        {"role": m.role, "content": m.content} for m in history_res.scalars().all()
    ][-10:]

    user_msg = Message(conversation_id=conv_id, role="user", content=payload.content)
    db.add(user_msg)
    await db.commit()

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n相关资料：\n" + context_text},
        *history_msgs,
        {"role": "user", "content": payload.content},
    ]

    sources_payload = [
        {
            "doc_id": s["doc_id"],
            "doc_name": s.get("doc_name", ""),
            "page": s["page"],
            "chunk_index": s["chunk_index"],
            "snippet": s["content"][:200],
        }
        for s in sources
    ]

    async def event_stream():
        full = ""
        try:
            async for delta in chat_stream(messages):
                full += delta
                yield f"data: {json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

        async with AsyncSessionLocal() as session:
            session.add(
                Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=full,
                    sources_json=json.dumps(sources_payload, ensure_ascii=False),
                )
            )
            await session.commit()

        yield f"data: {json.dumps({'done': True, 'sources': sources_payload}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
