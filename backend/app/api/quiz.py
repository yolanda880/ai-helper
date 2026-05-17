import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.models.document import Document
from app.models.quiz import Quiz, QuizAttempt
from app.models.chunk import Chunk
from app.services.parser import parse_document
from app.services.ai_client import chat_completion
from app.schemas import QuizGenerateIn, QuizSubmitIn

router = APIRouter(prefix="/quiz", tags=["quiz"])


QUIZ_PROMPT_TEMPLATE = """你是一位资深教研老师。请基于以下课程内容生成 {num} 道 {types_zh} 题。

题型说明：
- single_choice: 单选题，4个选项（options 为字符串数组），answer 为正确选项的字母（A/B/C/D）
- true_false: 判断题，answer 为 "对" 或 "错"，options 留空数组
- short_answer: 简答题，无 options，answer 为参考答案要点

要求：
1. 题目覆盖核心知识点，难度由浅入深
2. 若提供了多个文档，题目应覆盖各文档的核心知识
3. 每题给出标准答案与解析
4. 严格输出 JSON：{{"questions": [{{"type": "...", "question": "...", "options": [...], "answer": "...", "explanation": "..."}}]}}

课程内容：
{content}
"""

TYPE_MAP = {"single_choice": "单选", "true_false": "判断", "short_answer": "简答"}

SHORT_GRADE_PROMPT = """你是判分老师。判断学生回答是否覆盖了参考答案的关键要点。
仅输出 JSON：{{"correct": true|false, "score": 0-1 的小数, "feedback": "简短点评"}}

题目：{question}
参考答案：{ref}
学生回答：{ans}
"""


async def _load_doc_text(db: AsyncSession, doc: Document, max_chars: int) -> str:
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


async def _load_multi_content(
    db: AsyncSession, doc_ids: list[int], total_max: int = 20000
) -> tuple[str, list[Document]]:
    docs: list[Document] = []
    for did in doc_ids:
        d = await db.get(Document, did)
        if not d:
            raise HTTPException(404, f"Document {did} not found")
        docs.append(d)

    if not docs:
        return "", []

    per_doc = max(total_max // len(docs), 1500)
    parts: list[str] = []
    for d in docs:
        text = await _load_doc_text(db, d, per_doc)
        if text.strip():
            parts.append(f"=== 文档: {d.name} ===\n{text}")
    return "\n\n".join(parts), docs


@router.post("/generate")
async def generate_quiz(payload: QuizGenerateIn, db: AsyncSession = Depends(get_db)):
    doc_ids = payload.resolved_doc_ids()
    if not doc_ids:
        raise HTTPException(400, "doc_id or doc_ids required")

    content, docs = await _load_multi_content(db, doc_ids)
    if not content.strip():
        raise HTTPException(400, "Documents have no extractable text")
    types_zh = "、".join(TYPE_MAP.get(t, t) for t in payload.types)

    raw = await chat_completion(
        messages=[
            {"role": "system", "content": "You output strict JSON only."},
            {
                "role": "user",
                "content": QUIZ_PROMPT_TEMPLATE.format(
                    num=payload.num_questions, types_zh=types_zh, content=content
                ),
            },
        ],
        response_format={"type": "json_object"},
    )
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(502, "AI returned invalid JSON")
    questions = data.get("questions", [])

    title = (
        f"{docs[0].name} - 测验"
        if len(docs) == 1
        else f"{len(docs)} 个文档的综合测验"
    )
    quiz = Quiz(
        doc_id=doc_ids[0],
        title=title,
        questions_json=json.dumps(questions, ensure_ascii=False),
    )
    db.add(quiz)
    await db.commit()
    await db.refresh(quiz)
    return {
        "id": quiz.id,
        "doc_ids": doc_ids,
        "title": quiz.title,
        "questions": questions,
    }


@router.get("/{quiz_id}")
async def get_quiz(quiz_id: int, db: AsyncSession = Depends(get_db)):
    quiz = await db.get(Quiz, quiz_id)
    if not quiz:
        raise HTTPException(404, "Quiz not found")
    return {
        "id": quiz.id,
        "doc_id": quiz.doc_id,
        "title": quiz.title,
        "questions": json.loads(quiz.questions_json),
    }


async def _grade_short(question: str, ref: str, ans: str) -> dict:
    if not ans.strip():
        return {"correct": False, "score": 0.0, "feedback": "未作答"}
    raw = await chat_completion(
        messages=[
            {"role": "system", "content": "You output strict JSON only."},
            {"role": "user", "content": SHORT_GRADE_PROMPT.format(question=question, ref=ref, ans=ans)},
        ],
        response_format={"type": "json_object"},
        temperature=0.0,
    )
    try:
        d = json.loads(raw)
        return {
            "correct": bool(d.get("correct")),
            "score": float(d.get("score", 0.0)),
            "feedback": str(d.get("feedback", "")),
        }
    except (json.JSONDecodeError, ValueError, TypeError):
        return {"correct": False, "score": 0.0, "feedback": "评分失败"}


@router.post("/{quiz_id}/submit")
async def submit_quiz(quiz_id: int, payload: QuizSubmitIn, db: AsyncSession = Depends(get_db)):
    quiz = await db.get(Quiz, quiz_id)
    if not quiz:
        raise HTTPException(404, "Quiz not found")

    questions = json.loads(quiz.questions_json)
    total_score = 0.0
    results = []

    for q, ans in zip(questions, payload.answers):
        ans = ans or ""
        qtype = q.get("type", "")
        right = str(q.get("answer", ""))
        explanation = q.get("explanation", "")

        if qtype == "short_answer":
            graded = await _grade_short(q.get("question", ""), right, ans)
            total_score += graded["score"]
            results.append({
                "correct": graded["correct"],
                "score": graded["score"],
                "your_answer": ans,
                "right_answer": right,
                "explanation": explanation,
                "feedback": graded["feedback"],
            })
        else:
            is_right = ans.strip().lower() == right.strip().lower()
            total_score += 1.0 if is_right else 0.0
            results.append({
                "correct": is_right,
                "score": 1.0 if is_right else 0.0,
                "your_answer": ans,
                "right_answer": right,
                "explanation": explanation,
            })

    n = max(len(questions), 1)
    score = round(total_score / n * 100, 2)
    correct_count = sum(1 for r in results if r["correct"])
    attempt = QuizAttempt(
        quiz_id=quiz_id,
        answers_json=json.dumps(payload.answers, ensure_ascii=False),
        score=score,
    )
    db.add(attempt)
    await db.commit()
    return {
        "score": score,
        "correct": correct_count,
        "total": len(questions),
        "results": results,
    }
