import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.models.document import Document
from app.models.mindmap import MindMap
from app.models.chunk import Chunk
from app.services.parser import parse_document
from app.services.ai_client import chat_completion

router = APIRouter(prefix="/mindmap", tags=["mindmap"])


MINDMAP_PROMPT = """你是一位课程知识结构分析专家。请从以下课程资料中提取知识点结构，输出为层级化的JSON思维导图。

要求：
1. 根节点是课程主题（若有多个文档，根节点为综合主题）
2. 二级节点是主要章节/模块（3-8个）
3. 三级节点是关键知识点
4. 必要时可有四级（细分概念）
5. 节点标题简洁（不超过20字）

严格输出以下JSON格式，不要任何额外文字：
{
  "title": "课程主题",
  "children": [
    {"title": "章节1", "children": [{"title": "知识点1.1", "children": []}]}
  ]
}

课程资料：
"""


class MindMapGenIn(BaseModel):
    doc_ids: list[int]


async def _load_text_for_doc(db: AsyncSession, doc: Document, max_chars: int) -> str:
    res = await db.execute(
        select(Chunk).where(Chunk.doc_id == doc.id).order_by(Chunk.chunk_index.asc())
    )
    chunks = res.scalars().all()
    if chunks:
        text = "\n\n".join(c.content for c in chunks)
    else:
        parsed = parse_document(doc.file_path)
        text = "\n\n".join(c.content for c in parsed)
    return text[:max_chars]


async def _load_multi_text(db: AsyncSession, doc_ids: list[int], total_max: int = 30000) -> tuple[str, list[Document]]:
    docs: list[Document] = []
    for did in doc_ids:
        d = await db.get(Document, did)
        if not d:
            raise HTTPException(404, f"Document {did} not found")
        docs.append(d)

    if not docs:
        return "", []

    per_doc = max(total_max // len(docs), 2000)
    parts: list[str] = []
    for d in docs:
        text = await _load_text_for_doc(db, d, per_doc)
        if text.strip():
            parts.append(f"=== 文档: {d.name} ===\n{text}")
    return "\n\n".join(parts), docs


@router.post("/generate")
async def generate_mindmap_multi(payload: MindMapGenIn, db: AsyncSession = Depends(get_db)):
    if not payload.doc_ids:
        raise HTTPException(400, "doc_ids cannot be empty")

    text, docs = await _load_multi_text(db, payload.doc_ids)
    if not text.strip():
        raise HTTPException(400, "Documents have no extractable text")

    raw = await chat_completion(
        messages=[
            {"role": "system", "content": "You output strict JSON only."},
            {"role": "user", "content": MINDMAP_PROMPT + text},
        ],
        response_format={"type": "json_object"},
    )
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(502, "AI returned invalid JSON")

    primary_id = payload.doc_ids[0]
    mm = MindMap(doc_id=primary_id, json_data=json.dumps(data, ensure_ascii=False))
    db.add(mm)
    await db.commit()
    await db.refresh(mm)
    return {
        "id": mm.id,
        "doc_ids": payload.doc_ids,
        "data": data,
    }


@router.post("/generate/{doc_id}")
async def generate_mindmap(doc_id: int, db: AsyncSession = Depends(get_db)):
    return await generate_mindmap_multi(MindMapGenIn(doc_ids=[doc_id]), db)


@router.get("/{doc_id}")
async def get_mindmap(doc_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(MindMap).where(MindMap.doc_id == doc_id).order_by(MindMap.created_at.desc())
    )
    mm = result.scalars().first()
    if not mm:
        raise HTTPException(404, "Mindmap not generated yet")
    return {"id": mm.id, "doc_id": doc_id, "data": json.loads(mm.json_data)}
