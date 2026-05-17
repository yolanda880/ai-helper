import os
import hashlib
import asyncio
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, BackgroundTasks, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.db import get_db, AsyncSessionLocal
from app.core.config import settings
from app.models.document import Document
from app.models.chunk import Chunk
from app.schemas import DocumentOut
from app.services.rag import index_document, delete_index

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_TYPES = {".pdf", ".pptx", ".docx", ".doc"}


async def _index_in_background(doc_id: int) -> None:
    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, doc_id)
        if not doc:
            return
        doc.status = "indexing"
        await db.commit()
        try:
            n = await index_document(db, doc)
            doc.status = "indexed" if n > 0 else "empty"
            doc.error_msg = ""
        except Exception as e:
            doc.status = "failed"
            doc.error_msg = str(e)[:500]
        await db.commit()


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_TYPES:
        raise HTTPException(400, f"Unsupported file type: {suffix}")

    raw = await file.read()
    file_hash = hashlib.sha256(raw).hexdigest()

    existing = await db.execute(select(Document).where(Document.file_hash == file_hash))
    dup = existing.scalars().first()
    if dup:
        return dup

    os.makedirs(settings.upload_dir, exist_ok=True)
    safe_name = file.filename.replace("/", "_").replace("\\", "_")
    stored_name = f"{file_hash[:12]}_{safe_name}"
    path = os.path.join(settings.upload_dir, stored_name)
    with open(path, "wb") as f:
        f.write(raw)

    doc = Document(
        name=file.filename,
        file_path=path,
        file_type=suffix.lstrip("."),
        file_hash=file_hash,
        status="uploaded",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    background.add_task(_index_in_background, doc.id)
    return doc


@router.get("", response_model=list[DocumentOut])
async def list_documents(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Document).order_by(Document.uploaded_at.desc()))
    return result.scalars().all()


@router.get("/{doc_id}", response_model=DocumentOut)
async def get_document(doc_id: int, db: AsyncSession = Depends(get_db)):
    doc = await db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@router.post("/{doc_id}/reindex")
async def reindex(doc_id: int, background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    doc = await db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    background.add_task(_index_in_background, doc_id)
    return {"ok": True, "status": "queued"}


@router.delete("/{doc_id}")
async def delete_document(doc_id: int, db: AsyncSession = Depends(get_db)):
    doc = await db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    if os.path.exists(doc.file_path):
        try:
            os.remove(doc.file_path)
        except OSError:
            pass
    await delete_index(doc_id)
    await db.delete(doc)
    await db.commit()
    return {"ok": True}
