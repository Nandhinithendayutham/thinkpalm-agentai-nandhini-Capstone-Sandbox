"""document_reader tool: validates an uploaded PRD and extracts its text as requirement lines.

Supported: .pdf (pypdf), .docx (python-docx), .doc (Word 97-2003, read with olefile - no Word needed),
.txt / .md, and text typed into the UI.

Output format (what requirement_extractor reads), one line per item:
    # Heading
    - REQ-001: [Title] requirement text || Acceptance: criteria (Priority: High)
    - CLAR-001: [Topic] clarification text
    plain context line
"""

from __future__ import annotations

import io
import re
import struct
from pathlib import Path

SUPPORTED_SUFFIXES = (".pdf", ".docx", ".doc", ".txt", ".md")
ID_PATTERN = r"(?:REQ|FR|NFR|BR|SR|US|CLAR)-\d+"
REQ_ID = re.compile(rf"^({ID_PATTERN})\s*[:\-–.)]?\s*(.*)$", re.IGNORECASE)
BULLET = re.compile(r"^\s*(?:[-*•▪●]|\d+[.)])\s+")
MODAL = re.compile(r"\b(must|should|shall|will|requires?|required|needs? to|is rejected|returns?|can)\b",
                   re.IGNORECASE)

ID_HEADERS = {"id", "req", "req id", "requirement id", "no", "#", "s.no", "sl.no"}
TITLE_HEADERS = {"title", "name", "feature", "topic", "summary"}
TEXT_HEADERS = {"requirement", "requirements", "description", "details", "clarification required",
                "clarification", "user story"}
CRITERIA_HEADERS = {"acceptance criteria", "acceptance", "expected result", "expected outcome"}
LABELLED_HEADERS = {"priority", "status", "owner", "type", "category"}
HEADER_WORDS = ID_HEADERS | TITLE_HEADERS | TEXT_HEADERS | CRITERIA_HEADERS | LABELLED_HEADERS | {"notes", "rationale"}


class DocumentError(ValueError):
    """The upload is not a readable PRD (wrong type, empty, corrupt, encrypted ...)."""


# ------------------------------------------------------------------ validation
def validate_upload(name: str, data: bytes, max_mb: int = 10) -> None:
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise DocumentError(f"Unsupported file type '{suffix or 'none'}'. Upload a PDF, DOCX, DOC or TXT file.")
    if not data:
        raise DocumentError("The file is empty.")
    if len(data) > max_mb * 1024 * 1024:
        raise DocumentError(f"The file is larger than {max_mb} MB.")
    signatures = {".pdf": (b"%PDF",), ".docx": (b"PK\x03\x04",), ".doc": (b"\xd0\xcf\x11\xe0",)}
    if suffix in signatures and not data.startswith(signatures[suffix]):
        raise DocumentError(f"{name} does not look like a real {suffix} file (wrong file signature). "
                            f"Was it renamed from another format?")


# ------------------------------------------------------------------ normalisation
def _is_continuation(previous: str, line: str) -> bool:
    """A wrapped line continues the previous one if it starts in lower case or with a digit, or the previous
    line ends with a connecting word or comma (clearly mid-sentence)."""
    return line[0].islower() or line[0].isdigit() or bool(
        re.search(r"(,|-|\b(and|or|the|a|an|to|of|with|for|in|is|be|than|exceed|within|least|most))$", previous))


def to_requirement_lines(lines: list[str]) -> str:
    """Normalise document lines: IDs and bullets become '- ' lines, short numbered titles become headings,
    and wrapped continuation lines (PDF / TXT) are joined to the requirement they belong to."""
    out: list[str] = []
    for raw in lines:
        line = " ".join(raw.split())
        if not line:
            continue
        if m := REQ_ID.match(line):
            out.append(f"- {m.group(1).upper()}: {m.group(2)}")
        elif line.startswith("#"):
            out.append(line)
        elif BULLET.match(line):
            body = BULLET.sub("", line)
            numbered_heading = re.match(r"^\d+[.)]", line) and len(body) < 60 and not MODAL.search(body) \
                and not body.endswith(".")
            out.append(f"# {body}" if numbered_heading else f"- {body}")
        elif out and out[-1].startswith("- ") and _is_continuation(out[-1], line):
            out[-1] = f"{out[-1]} {line}"  # continuation of a wrapped requirement line (PDF / TXT)
        elif len(line) >= 15 and MODAL.search(line):
            out.append(f"- {line}")
        else:
            out.append(line)  # context / prose: kept, but not a requirement
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ .docx
def _row_line(header: list[str], cells: list[str]) -> str:
    pairs = list(zip(header, cells, strict=True))
    get = lambda names: " ".join(c for h, c in pairs if h in names and c)  # noqa: E731
    id_text, title, text, criteria = get(ID_HEADERS), get(TITLE_HEADERS), get(TEXT_HEADERS), get(CRITERIA_HEADERS)
    known = ID_HEADERS | TITLE_HEADERS | TEXT_HEADERS | CRITERIA_HEADERS | LABELLED_HEADERS
    text = " ".join([text, *[c for h, c in pairs if c and h not in known]]).strip()
    line = f"{id_text}: " if id_text else ""
    line += f"[{title}] " if title else ""
    line += text
    if criteria:
        line += f" || Acceptance: {criteria}"
    line += "".join(f" ({h.title()}: {c})" for h, c in pairs if c and h in LABELLED_HEADERS)
    return line.strip()


def _table_rows(table) -> list[str]:
    rows, header = [], None
    for i, row in enumerate(table.rows):
        cells = [" ".join(c.text.split()) for c in row.cells]
        if not any(cells):
            continue
        if i == 0 and all(c.lower() in HEADER_WORDS or not c for c in cells):
            header = [c.lower() for c in cells]
            continue
        if header and len(header) == len(cells):
            rows.append(_row_line(header, cells))
        else:
            rows.append(" ".join(dict.fromkeys(c for c in cells if c)))  # merged cells repeat: keep once
    return rows


def read_docx(data: bytes) -> str:
    from docx import Document
    from docx.table import Table

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentError(f"Cannot open the file as a .docx document: {exc}") from exc
    lines: list[str] = []
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            lines += _table_rows(block)
            continue
        text = block.text.strip()
        if not text:
            continue
        style = (block.style.name if block.style is not None else "").lower()
        is_list = "list" in style or (block._p.pPr is not None and block._p.pPr.numPr is not None)
        if style.startswith("heading") or style == "title":
            lines.append(f"# {text}")
        elif is_list and not BULLET.match(text) and not REQ_ID.match(text):
            lines.append(f"- {text}")
        else:
            lines.append(text)
    return to_requirement_lines(lines)


# ------------------------------------------------------------------ .pdf
def read_pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentError("The PDF is password-protected. Remove the password and upload it again.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except PdfReadError as exc:
        raise DocumentError(f"Cannot read the PDF: {exc}") from exc
    if not text.strip():
        raise DocumentError("No text found in the PDF. It may be a scanned image; upload a text-based PDF or DOCX.")
    return to_requirement_lines(text.splitlines())


# ------------------------------------------------------------------ .doc (Word 97-2003 binary)
def _u16(b: bytes, off: int) -> int:
    return struct.unpack_from("<H", b, off)[0]


def _u32(b: bytes, off: int) -> int:
    return struct.unpack_from("<I", b, off)[0]


def doc_text_from_streams(word: bytes, table: bytes) -> str:
    """Rebuild the text from the WordDocument stream and its table stream ([MS-DOC] piece table)."""
    if len(word) < 0x1AA or _u16(word, 0) != 0xA5EC:
        raise DocumentError("Not a Word 97-2003 document (bad FIB signature)")
    fc_clx, lcb_clx = _u32(word, 0x1A2), _u32(word, 0x1A6)
    clx = table[fc_clx: fc_clx + lcb_clx]
    i = 0
    while i < len(clx) and clx[i] == 0x01:  # skip Prc (property modifiers)
        i += 3 + _u16(clx, i + 1)
    if i >= len(clx) or clx[i] != 0x02:
        raise DocumentError("Piece table (Pcdt) not found in the .doc file")
    lcb = _u32(clx, i + 1)
    plc = clx[i + 5: i + 5 + lcb]
    n = (lcb - 4) // 12
    cps = [_u32(plc, 4 * k) for k in range(n + 1)]
    parts = []
    for k in range(n):
        fc = _u32(plc, 4 * (n + 1) + 8 * k + 2)
        count = cps[k + 1] - cps[k]
        if fc & 0x40000000:  # compressed: 8-bit cp1252
            start = (fc & 0x3FFFFFFF) // 2
            parts.append(word[start: start + count].decode("cp1252", errors="replace"))
        else:                # UTF-16LE
            parts.append(word[fc: fc + 2 * count].decode("utf-16-le", errors="replace"))
    text = "".join(parts)
    text = re.sub(r"\x13[^\x14\x15]*\x14?", "", text).replace("\x15", "")  # drop field codes, keep results
    text = text.replace("\x07\x07", "\r").replace("\x07", "\t")             # table cell / row marks
    text = re.sub(r"[\x0b\x0c\r]", "\n", text)
    return re.sub(r"[\x00-\x08\x0e-\x1f]", "", text)


def read_doc(data: bytes) -> str:
    import olefile

    if not olefile.isOleFile(io.BytesIO(data)):
        raise DocumentError("Not a Word 97-2003 .doc file. If it is really a .docx, rename it.")
    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        if not ole.exists("WordDocument"):
            raise DocumentError("The .doc file has no WordDocument stream")
        word = ole.openstream("WordDocument").read()
        if _u16(word, 0x0A) & 0x0100:
            raise DocumentError("The .doc file is password-protected")
        table_name = "1Table" if _u16(word, 0x0A) & 0x0200 else "0Table"
        if not ole.exists(table_name):
            raise DocumentError(f"The .doc file has no {table_name} stream")
        table = ole.openstream(table_name).read()
    lines = []
    for line in doc_text_from_streams(word, table).split("\n"):
        cells = [c.strip() for c in line.split("\t") if c.strip()]
        if not cells or (len(cells) > 1 and all(c.lower() in HEADER_WORDS for c in cells)):
            continue
        lines.append(f"{cells[0]}: {' '.join(cells[1:])}" if len(cells) > 1 and REQ_ID.match(cells[0])
                     else " ".join(cells))
    return to_requirement_lines(lines)


# ------------------------------------------------------------------ entry points
def read_bytes(name: str, data: bytes, max_mb: int = 10) -> str:
    validate_upload(name, data, max_mb)
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        text = read_pdf(data)
    elif suffix == ".docx":
        text = read_docx(data)
    elif suffix == ".doc":
        text = read_doc(data)
    else:
        try:
            text = to_requirement_lines(data.decode("utf-8-sig").splitlines())
        except UnicodeDecodeError:
            text = to_requirement_lines(data.decode("cp1252", errors="replace").splitlines())
    if not text.strip():
        raise DocumentError("No text could be extracted from the document.")
    return text


def read_document(path: Path | str, max_mb: int = 10) -> str:
    path = Path(path)
    if not path.exists():
        raise DocumentError(f"File not found: {path}")
    return read_bytes(path.name, path.read_bytes(), max_mb)


def read_text_input(text: str) -> str:
    if not text.strip():
        raise DocumentError("Enter at least one requirement.")
    return to_requirement_lines(text.splitlines())
