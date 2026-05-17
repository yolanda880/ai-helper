from pathlib import Path

import numpy as np
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import Document
from app.models.chunk import Chunk
from app.services.parser import parse_document, split_text
from app.services.ai_client import embed_texts


def _embeddings_path(doc_id: int) -> Path:
    d = Path(settings.chroma_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d / f"doc_{doc_id}.npz"


def _re_split(content: str, source: str, max_chars: int = 800) -> list[str]:
    if len(content) <= max_chars:
        return [content]
    pieces = [c.content for c in split_text(content, source=source, max_chars=max_chars)]
    return [p for p in pieces if p.strip()]


async def index_document(db: AsyncSession, doc: Document) -> int:
    await db.execute(delete(Chunk).where(Chunk.doc_id == doc.id))
    await db.commit()

    parsed = parse_document(doc.file_path)
    fine: list[tuple[str, int]] = []
    for ch in parsed:
        for piece in _re_split(ch.content, source=ch.source):
            fine.append((piece, ch.page))

    if not fine:
        return 0

    all_vectors: list[list[float]] = []
    BATCH = 6
    total = 0

    for i in range(0, len(fine), BATCH):
        batch = fine[i : i + BATCH]
        texts = [t for t, _ in batch]
        try:
            vectors = await embed_texts(texts)
        except Exception as e:
            raise RuntimeError(f"Embedding failed: {e}") from e

        all_vectors.extend(vectors)
        chunk_rows = []
        for j, (text, page) in enumerate(batch):
            idx = i + j
            chunk_rows.append(
                Chunk(
                    doc_id=doc.id,
                    content=text,
                    page=page,
                    chunk_index=idx,
                    embedding_id=f"{doc.id}:{idx}",
                )
            )
        db.add_all(chunk_rows)
        await db.commit()
        total += len(batch)

    matrix = np.array(all_vectors, dtype=np.float32)
    np.savez_compressed(str(_embeddings_path(doc.id)), embeddings=matrix)
    return total


async def retrieve(db: AsyncSession, doc_id: int, query: str, k: int = 5) -> list[dict]:
    path = _embeddings_path(doc_id)
    if not path.exists():
        return []

    try:
        query_vec = (await embed_texts([query]))[0]
    except Exception:
        return []

    data = np.load(str(path))
    matrix = data["embeddings"]

    qv = np.array(query_vec, dtype=np.float32)
    qv = qv / (np.linalg.norm(qv) + 1e-10)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-10
    normed = matrix / norms
    scores = normed @ qv

    top_k = min(k, len(scores))
    indices = np.argsort(scores)[::-1][:top_k]

    res = await db.execute(
        select(Chunk).where(Chunk.doc_id == doc_id).order_by(Chunk.chunk_index.asc())
    )
    chunks = res.scalars().all()

    out: list[dict] = []
    for idx in indices:
        if idx < len(chunks):
            c = chunks[idx]
            out.append({
                "doc_id": doc_id,
                "content": c.content,
                "page": c.page,
                "chunk_index": c.chunk_index,
                "score": float(scores[idx]),
            })
    return out


async def retrieve_multi(
    db: AsyncSession,
    doc_ids: list[int],
    query: str,
    k: int = 5,
    per_doc_k: int | None = None,
    ensure_doc_coverage: bool = False,
) -> list[dict]:
    """Retrieve chunks across multiple documents.

    By default this returns the global top-k chunks. When ensure_doc_coverage is
    true, it also includes the top chunks from every document before applying the
    final cap, which is better for broad "summarize all documents" questions.
    """
    if not doc_ids:
        return []

    try:
        query_vec = (await embed_texts([query]))[0]
    except Exception:
        return []

    qv = np.array(query_vec, dtype=np.float32)
    qv = qv / (np.linalg.norm(qv) + 1e-10)

    all_hits: list[tuple[float, int, int]] = []  # (score, doc_id, chunk_index_in_doc)
    covered_hits: list[tuple[float, int, int]] = []
    per_doc_limit = per_doc_k or k

    for doc_id in doc_ids:
        path = _embeddings_path(doc_id)
        if not path.exists():
            continue
        data = np.load(str(path))
        matrix = data["embeddings"]
        if matrix.size == 0:
            continue
        norms = np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-10
        normed = matrix / norms
        scores = normed @ qv
        for i, s in enumerate(scores):
            all_hits.append((float(s), doc_id, i))
        if ensure_doc_coverage:
            top_k_for_doc = min(per_doc_limit, len(scores))
            for i in np.argsort(scores)[::-1][:top_k_for_doc]:
                covered_hits.append((float(scores[i]), doc_id, int(i)))

    all_hits.sort(key=lambda x: x[0], reverse=True)
    if ensure_doc_coverage:
        seen: set[tuple[int, int]] = set()
        top = []
        for hit in covered_hits + all_hits:
            key = (hit[1], hit[2])
            if key in seen:
                continue
            seen.add(key)
            top.append(hit)
            if len(top) >= k:
                break
    else:
        top = all_hits[:k]
    if not top:
        return []

    out: list[dict] = []
    chunk_cache: dict[int, list[Chunk]] = {}
    doc_cache: dict[int, Document | None] = {}

    for score, doc_id, chunk_idx in top:
        if doc_id not in chunk_cache:
            res = await db.execute(
                select(Chunk).where(Chunk.doc_id == doc_id).order_by(Chunk.chunk_index.asc())
            )
            chunk_cache[doc_id] = res.scalars().all()
        if doc_id not in doc_cache:
            doc_cache[doc_id] = await db.get(Document, doc_id)

        chunks = chunk_cache[doc_id]
        if chunk_idx < len(chunks):
            c = chunks[chunk_idx]
            doc = doc_cache[doc_id]
            out.append({
                "doc_id": doc_id,
                "doc_name": doc.name if doc else "",
                "content": c.content,
                "page": c.page,
                "chunk_index": c.chunk_index,
                "score": score,
            })
    return out


async def load_balanced_context(
    db: AsyncSession,
    doc_ids: list[int],
    total_max_chars: int = 48000,
) -> list[dict]:
    """Load an even sample from every document for broad summary tasks."""
    if not doc_ids:
        return []

    per_doc_budget = max(total_max_chars // len(doc_ids), 1200)
    out: list[dict] = []

    for doc_id in doc_ids:
        doc = await db.get(Document, doc_id)
        if not doc:
            continue

        res = await db.execute(
            select(Chunk).where(Chunk.doc_id == doc_id).order_by(Chunk.chunk_index.asc())
        )
        chunks = res.scalars().all()
        if not chunks:
            continue

        total_len = sum(len(c.content) for c in chunks)
        if total_len <= per_doc_budget:
            selected = chunks
        else:
            sample_count = max(1, min(len(chunks), per_doc_budget // 800))
            indices = np.linspace(0, len(chunks) - 1, num=sample_count, dtype=int)
            selected = [chunks[int(i)] for i in dict.fromkeys(indices)]

        used = 0
        for c in selected:
            remaining = per_doc_budget - used
            if remaining <= 0:
                break
            content = c.content[:remaining]
            used += len(content)
            out.append({
                "doc_id": doc_id,
                "doc_name": doc.name,
                "content": content,
                "page": c.page,
                "chunk_index": c.chunk_index,
                "score": 0.0,
            })

    return out


async def delete_index(doc_id: int) -> None:
    path = _embeddings_path(doc_id)
    if path.exists():
        path.unlink()
