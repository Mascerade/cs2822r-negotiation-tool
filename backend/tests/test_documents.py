from __future__ import annotations

import io
from pathlib import Path

import docx
import pytest

from app.documents import UnsupportedDocumentError, clean_filename, extract_document

SAMPLES = Path(__file__).resolve().parents[2] / "negotiation-docs"
FWB_ROLECARD = SAMPLES / "fwb-docs" / "FWB" / "Rolecard.docx"


def _make_docx(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    document = docx.Document()
    for p in paragraphs:
        document.add_paragraph(p)
    if table:
        t = document.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, value in enumerate(row):
                t.cell(r, c).text = value
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def test_docx_paragraphs_and_tables_in_order():
    data = _make_docx(["Intro line", "Second line"], table=[["Time", "Event"], ["09:00", "Convoy arrives"]])
    doc = extract_document("Security Log.docx", data)
    assert doc.text.splitlines()[0] == "Intro line"
    assert "Time | Event" in doc.text
    assert "09:00 | Convoy arrives" in doc.text
    assert doc.word_count > 0 and doc.est_tokens > 0


def test_plain_text_and_markdown():
    doc = extract_document("notes.md", b"# Heading\n\n\n\nBody")
    assert doc.text == "# Heading\n\nBody"


def test_unsupported_extension():
    with pytest.raises(UnsupportedDocumentError):
        extract_document("image.png", b"...")


def test_clean_filename_strips_folders_and_copy_prefix():
    assert clean_filename("FWB/Copy of Rolecard.docx") == "Rolecard.docx"


@pytest.mark.skipif(not FWB_ROLECARD.exists(), reason="sample docs not present")
def test_sample_rolecard_extracts():
    path = FWB_ROLECARD
    doc = extract_document(path.name, path.read_bytes())
    assert "Food Without Border" in doc.text
    assert doc.word_count > 300
