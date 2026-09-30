"""Plain-text extraction for uploaded case documents."""

from __future__ import annotations

import io
import re
import uuid
from pathlib import PurePath

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from .schemas import ExtractedDocument

SUPPORTED_EXTENSIONS = {".docx", ".pdf", ".txt", ".md"}


class UnsupportedDocumentError(ValueError):
    pass


def estimate_tokens(text: str) -> int:
    """Rough estimate (~4 characters per token) for display purposes only."""
    return max(1, round(len(text) / 4)) if text else 0


def _docx_text(data: bytes) -> str:
    document = docx.Document(io.BytesIO(data))
    blocks: list[str] = []
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            if item.text.strip():
                blocks.append(item.text.strip())
        elif isinstance(item, Table):
            for row in item.rows:
                cells = [c.text.strip() for c in row.cells]
                # Merged cells repeat; keep each distinct value once, in order.
                deduped = list(dict.fromkeys(c for c in cells if c))
                if deduped:
                    blocks.append(" | ".join(deduped))
    return "\n\n".join(blocks)


def _pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()


def _plain_text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def clean_filename(filename: str) -> str:
    """Strip folder components and the 'Copy of ' prefix Google Drive exports add."""
    name = PurePath(filename.replace("\\", "/")).name
    return re.sub(r"^Copy of\s+", "", name)


def extract_text(filename: str, data: bytes) -> str:
    ext = PurePath(filename).suffix.lower()
    if ext == ".docx":
        text = _docx_text(data)
    elif ext == ".pdf":
        text = _pdf_text(data)
    elif ext in {".txt", ".md"}:
        text = _plain_text(data)
    else:
        raise UnsupportedDocumentError(f"Unsupported file type {ext or '(none)'}; use .docx, .pdf, .txt or .md")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_document(filename: str, data: bytes) -> ExtractedDocument:
    text = extract_text(filename, data)
    return ExtractedDocument(
        id=uuid.uuid4().hex,
        filename=clean_filename(filename),
        text=text,
        word_count=len(text.split()),
        est_tokens=estimate_tokens(text),
    )
