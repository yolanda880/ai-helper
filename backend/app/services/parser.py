from pathlib import Path
from dataclasses import dataclass

import fitz
from pptx import Presentation
from docx import Document as DocxDocument


@dataclass
class Chunk:
    content: str
    page: int
    source: str


def parse_pdf(path: str) -> list[Chunk]:
    doc = fitz.open(path)
    chunks: list[Chunk] = []
    for i, page in enumerate(doc):
        text = page.get_text("text").strip()
        if text:
            chunks.append(Chunk(content=text, page=i + 1, source=Path(path).name))
    doc.close()
    return chunks


def parse_pptx(path: str) -> list[Chunk]:
    prs = Presentation(path)
    chunks: list[Chunk] = []
    for i, slide in enumerate(prs.slides):
        texts = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                texts.append(shape.text.strip())
        if texts:
            chunks.append(Chunk(content="\n".join(texts), page=i + 1, source=Path(path).name))
    return chunks


def parse_docx(path: str) -> list[Chunk]:
    doc = DocxDocument(path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    full = "\n".join(paragraphs)
    return split_text(full, source=Path(path).name)


def split_text(text: str, source: str, max_chars: int = 1200) -> list[Chunk]:
    chunks: list[Chunk] = []
    buf, page = "", 1
    for para in text.split("\n"):
        if len(buf) + len(para) > max_chars and buf:
            chunks.append(Chunk(content=buf, page=page, source=source))
            buf, page = para, page + 1
        else:
            buf = buf + "\n" + para if buf else para
    if buf:
        chunks.append(Chunk(content=buf, page=page, source=source))
    return chunks


def parse_document(path: str) -> list[Chunk]:
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(path)
    if suffix == ".pptx":
        return parse_pptx(path)
    if suffix in (".docx", ".doc"):
        return parse_docx(path)
    raise ValueError(f"Unsupported file type: {suffix}")
