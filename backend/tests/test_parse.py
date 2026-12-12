"""Parsing tests (Phase 8.4) — synthetic fixtures only (C-8, R-3)."""
from __future__ import annotations

import pymupdf
import pytest

from app.pipeline.parse import (
    Chunk,
    NoTextLayerError,
    _split_paragraphs,
    parse_docx,
    parse_pdf,
)
from tests.fixtures.make_fixtures import (
    SYNTHETIC_CLAUSES,
    build_synthetic_docx_bytes,
    build_synthetic_docx_with_merged_table_bytes,
    build_synthetic_docx_with_table_bytes,
    build_synthetic_pdf_bytes,
)

# ── helpers ──────────────────────────────────────────────────────────────────

def _pdf_page_texts(file_bytes: bytes) -> list[str]:
    """The exact per-page text PyMuPDF extracts — ground truth for offsets."""
    doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    try:
        return [page.get_text("text") for page in doc]
    finally:
        doc.close()


# ── PDF ──────────────────────────────────────────────────────────────────────

def test_pdf_offset_reconstruction_is_exact() -> None:
    pdf = build_synthetic_pdf_bytes()
    chunks = parse_pdf(pdf)
    ground_truth = "".join(_pdf_page_texts(pdf))

    # Chunks now cover every character (separators absorbed) — exact rebuild.
    assert "".join(c.text for c in chunks) == ground_truth


def test_pdf_offsets_are_contiguous_and_non_overlapping() -> None:
    pdf = build_synthetic_pdf_bytes()
    chunks = parse_pdf(pdf)
    page_texts = _pdf_page_texts(pdf)

    # Within each page, chunk ranges must sit inside that page's global span.
    span_start = 0
    for page_index, page_text in enumerate(page_texts, start=1):
        span_end = span_start + len(page_text)
        page_chunks = [c for c in chunks if c.page_number == page_index]
        for c in page_chunks:
            assert span_start <= c.char_start
            assert c.char_end <= span_end
        span_start = span_end


def test_pdf_page_numbers_correct() -> None:
    # 5 clauses, 2 per page → 3 pages (2, 2, 1)
    chunks = parse_pdf(build_synthetic_pdf_bytes(clauses_per_page=2))
    pages = {c.page_number for c in chunks if c.text.strip()}
    assert pages == {1, 2, 3}

    content_per_page = {
        p: sum(1 for c in chunks if c.page_number == p and c.text.strip())
        for p in pages
    }
    assert all(n <= 2 for n in content_per_page.values())
    assert sum(n for n in content_per_page.values()) >= len(SYNTHETIC_CLAUSES)


def test_pdf_global_offsets_are_monotonic() -> None:
    chunks = parse_pdf(build_synthetic_pdf_bytes())
    starts = [c.char_start for c in chunks if c.text.strip()]
    ends = [c.char_end for c in chunks if c.text.strip()]
    assert starts == sorted(starts)
    assert all(s < e for s, e in zip(starts, ends, strict=True))


def test_scanned_pdf_raises_no_text_layer() -> None:
    # Build a genuinely image-only PDF (no text inserted).
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 400, 200))  # shapes, no text
    import io

    buf = io.BytesIO()
    doc.save(buf)
    doc.close()

    with pytest.raises(NoTextLayerError):
        parse_pdf(buf.getvalue())


# ── DOCX ─────────────────────────────────────────────────────────────────────

def test_docx_paragraph_chunks_with_locators() -> None:
    chunks = parse_docx(build_synthetic_docx_bytes())
    clause_chunks = [c for c in chunks if c.text.startswith(("1.", "2.", "3.", "4.", "5."))]
    assert len(clause_chunks) == len(SYNTHETIC_CLAUSES)
    for chunk in clause_chunks:
        assert chunk.page_number is None
        assert "paragraph_index" in chunk.extra


def test_docx_offsets_reconstruct_clauses() -> None:
    chunks = parse_docx(build_synthetic_docx_bytes())
    clause_chunks = [c for c in chunks if c.text.startswith(("1.", "2.", "3.", "4.", "5."))]
    for chunk, expected in zip(clause_chunks, SYNTHETIC_CLAUSES, strict=True):
        assert chunk.text.rstrip("\n") == expected
        assert chunk.char_end - chunk.char_start == len(chunk.text)


def test_docx_table_cells_are_parsed_in_document_order() -> None:
    chunks = parse_docx(build_synthetic_docx_with_table_bytes())
    joined = "".join(c.text for c in chunks)

    # The obligation lives only in a table cell and must survive parsing.
    assert "Client shall pay $2,000.00 annually upon renewal." in joined
    assert joined.index("1. Payment") < joined.index("Renewal fee") < joined.index("3. Governing Law")

    # Offsets still cover the joined text exactly and contiguously.
    offset = 0
    for chunk in chunks:
        assert chunk.char_start == offset
        assert chunk.char_end == offset + len(chunk.text)
        offset = chunk.char_end
    assert offset == len(joined)


def test_docx_merged_cells_are_emitted_once() -> None:
    """A merged header repeats in `row.cells`; its text must appear once."""
    chunks = parse_docx(build_synthetic_docx_with_merged_table_bytes())
    joined = "".join(c.text for c in chunks)

    assert joined.count("Payment schedule") == 1
    assert "Renewal" in joined
    assert "Client shall pay $2,000.00 annually." in joined
    assert joined.index("1. Fees") < joined.index("Renewal") < joined.index("3. Governing Law")


# ── splitting helper ─────────────────────────────────────────────────────────

def test_split_paragraphs_preserves_every_character() -> None:
    # No trailing newline: parts must rebuild the text exactly.
    page = "Para one.\n\nPara two.\n\nsecond line"
    assert "".join(_split_paragraphs(page)) == page

    # With trailing newline(s): also exact.
    page2 = "Para one.\n\nPara two.\n\n"
    assert "".join(_split_paragraphs(page2)) == page2


def test_chunk_is_immutable_shape() -> None:
    c = Chunk(text="x", page_number=1, char_start=0, char_end=1)
    assert c.document_id == ""
    assert isinstance(c.extra, dict)
