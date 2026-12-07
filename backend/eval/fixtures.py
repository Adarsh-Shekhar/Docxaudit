"""Render the labeled dataset to DOCX/PDF bytes (Phase 31.1).

Synthetic only (C-8, R-3). Layout is deterministic so the eval harness can be
reproduced byte-for-byte. Clauses are numbered in contract order, which is
also what the parser uses as a chunk boundary.
"""
from __future__ import annotations

import io
import textwrap
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

from eval.dataset import EvalDocument

_WRAP_WIDTH = 95
_LINE_HEIGHT = 14
_TOP_MARGIN = 72
_CLAUSES_PER_PAGE = 3


def numbered_clauses(document: EvalDocument) -> list[str]:
    """Render clause bodies with the `1. ` prefixes used in both formats."""
    return [f"{index}. {clause.text}" for index, clause in enumerate(document.clauses, start=1)]


def render_docx(document: EvalDocument) -> bytes:
    """One clause per paragraph, plus a title heading."""
    doc = DocxDocument()
    doc.add_heading(document.title, level=1)
    for clause in numbered_clauses(document):
        doc.add_paragraph(clause)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def render_pdf(document: EvalDocument) -> bytes:
    """One clause per wrapped paragraph, separated by blank lines."""
    doc = pymupdf.open()
    clauses = numbered_clauses(document)
    for page_start in range(0, len(clauses), _CLAUSES_PER_PAGE):
        page = doc.new_page()
        y = _TOP_MARGIN
        for clause in clauses[page_start : page_start + _CLAUSES_PER_PAGE]:
            for line in textwrap.wrap(clause, _WRAP_WIDTH):
                page.insert_text((72, y), line, fontsize=10, fontname="helv")
                y += _LINE_HEIGHT
            y += _LINE_HEIGHT * 2
    out = io.BytesIO()
    doc.save(out)
    doc.close()
    return out.getvalue()


def render(document: EvalDocument) -> tuple[bytes, str]:
    """Return `(bytes, mime_type)` for the document's declared format."""
    if document.fmt == "docx":
        return render_docx(document), (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    if document.fmt == "pdf":
        return render_pdf(document), "application/pdf"
    msg = f"Unknown eval format {document.fmt!r}"
    raise ValueError(msg)


def write_document(document: EvalDocument, directory: Path) -> Path:
    """Persist the rendered document (useful for manual inspection)."""
    data, _mime = render(document)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{document.id}.{document.fmt}"
    path.write_bytes(data)
    return path
