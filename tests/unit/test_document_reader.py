import struct

import pytest
from docx import Document

from requirements.make_samples import minimal_pdf
from taas_pipeline.tools.document_reader import (
    DocumentError,
    doc_text_from_streams,
    read_bytes,
    read_text_input,
    to_requirement_lines,
    validate_upload,
)


def test_docx_table_keeps_title_acceptance_and_priority(tmp_path):
    doc = Document()
    doc.add_heading("Login PRD", 0)
    doc.add_paragraph("Context paragraph about the platform.")
    table = doc.add_table(rows=1, cols=4)
    for cell, text in zip(table.rows[0].cells, ("ID", "Title", "Requirement", "Acceptance Criteria"), strict=True):
        cell.text = text
    row = table.add_row().cells
    row[0].text, row[1].text = "REQ-001", "Email format"
    row[2].text, row[3].text = "The email shall be validated.", "A malformed email is rejected."
    doc.add_paragraph("Sending an SMS requires a valid bearer token.", style="List Bullet")
    path = tmp_path / "prd.docx"
    doc.save(path)

    text = read_bytes("prd.docx", path.read_bytes())
    assert "# Login PRD" in text
    assert "- REQ-001: [Email format] The email shall be validated. || Acceptance: A malformed email is rejected." in text
    assert "- Sending an SMS requires a valid bearer token." in text
    assert "\nContext paragraph about the platform.\n" in text


def test_pdf_text_is_extracted_and_wrapped_lines_joined():
    pdf = minimal_pdf(["5. Functional requirements", "REQ-001: The SMS message must not exceed 160 characters",
                       "and must not be empty.", "REQ-002: The amount must be greater than 0."])
    text = read_bytes("prd.pdf", pdf)
    assert "# Functional requirements" in text
    assert "- REQ-001: The SMS message must not exceed 160 characters and must not be empty." in text
    assert "- REQ-002: The amount must be greater than 0." in text


def test_validation_rejects_bad_uploads():
    with pytest.raises(DocumentError, match="Unsupported"):
        validate_upload("prd.xlsx", b"x")
    with pytest.raises(DocumentError, match="empty"):
        validate_upload("prd.txt", b"")
    with pytest.raises(DocumentError, match="signature"):
        validate_upload("prd.docx", b"just text renamed to docx")
    with pytest.raises(DocumentError, match="larger"):
        validate_upload("prd.txt", b"x" * (2 * 1024 * 1024), max_mb=1)
    with pytest.raises(DocumentError):
        read_text_input("   ")


def test_text_input_and_normalisation():
    out = to_requirement_lines(["1. Purpose", "REQ-9 The API should return 404", "Overview text",
                                "- The SMS message must not exceed", "160 characters.", "Next paragraph."])
    assert out.splitlines() == ["# Purpose", "- REQ-9: The API should return 404", "Overview text",
                                "- The SMS message must not exceed 160 characters.", "Next paragraph."]


def _word_streams(pieces):
    """Minimal Word 97 WordDocument + table stream with a piece table. pieces: list of (text, compressed)."""
    word = bytearray(0x800)
    struct.pack_into("<H", word, 0, 0xA5EC)
    struct.pack_into("<H", word, 0x0A, 0x0200)
    cps, pcds, cp = [0], b"", 0
    for text, compressed in pieces:
        data = text.encode("cp1252" if compressed else "utf-16-le")
        offset = len(word)
        word += data
        pcds += struct.pack("<HIH", 0, (offset * 2) | 0x40000000 if compressed else offset, 0)
        cp += len(text)
        cps.append(cp)
    plc = b"".join(struct.pack("<I", c) for c in cps) + pcds
    clx = b"\x01" + struct.pack("<H", 2) + b"\x00\x00" + b"\x02" + struct.pack("<I", len(plc)) + plc
    struct.pack_into("<II", word, 0x1A2, 0, len(clx))
    return bytes(word), clx


def test_doc_piece_table_compressed_and_unicode_pieces():
    word, table = _word_streams([
        ("REQ-001: SMS must not exceed 160 characters.\r", True),
        ("Charge in ₹ must be greater than 0.\r", False),
    ])
    text = doc_text_from_streams(word, table)
    assert "REQ-001: SMS must not exceed 160 characters." in text
    assert "Charge in ₹ must be greater than 0." in text
    with pytest.raises(DocumentError):
        doc_text_from_streams(b"\x00" * 0x200, b"")
