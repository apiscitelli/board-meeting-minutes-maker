# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read transcripts and agendas from .txt, .docx and .pdf files."""

from __future__ import annotations

import re
from pathlib import Path

SUPPORTED_EXTENSIONS = (".txt", ".md", ".vtt", ".srt", ".docx", ".pdf")


class ReadError(Exception):
    pass


def read_document(path: str | Path) -> str:
    """Return the plain text of a .txt, .md, .docx or .pdf file."""
    path = Path(path)
    if not path.exists():
        raise ReadError(f"File not found: {path}")
    ext = path.suffix.lower()
    if ext in (".txt", ".md", ".vtt", ".srt"):
        text = _read_text(path)
    elif ext == ".docx":
        text = _read_docx(path)
    elif ext == ".pdf":
        text = _read_pdf(path)
    else:
        raise ReadError(
            f"Unsupported file type '{ext}'. Use one of: {', '.join(SUPPORTED_EXTENSIONS)}"
        )
    text = _tidy(text)
    if not text.strip():
        raise ReadError(
            f"No text could be read from {path.name}. "
            "(If it is a scanned PDF, it needs to be converted to text first.)"
        )
    return text


def _read_text(path: Path) -> str:
    start = path.open("rb").read(400)
    really = ("a Word file" if start.startswith(b"PK\x03\x04") else "a PDF" if start.startswith(b"%PDF")
              else "an older kind of Word file" if start.startswith((b"{\\rtf", b"\xd0\xcf\x11\xe0")) else "")
    if really:
        raise ReadError(f"{path.name} isn't a text file. It looks like {really} with a changed name. Open the "
                        "original in Word, save it as a Word file (.docx), then use that.")
    # Notepad can save two bytes for each letter, which shows as a zero beside each plain letter.
    zeros = [start[side::2].count(0) > len(start) / 4 for side in (0, 1)]
    if start.startswith((b"\xff\xfe", b"\xfe\xff")) or any(zeros):
        encoding = "utf-16" if start[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-16-be" if zeros[0] else "utf-16-le"
        return path.read_bytes().decode(encoding, errors="replace")
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ReadError(f"Could not decode {path.name}")


def _read_docx(path: Path) -> str:
    try:
        import docx  # python-docx
    except ImportError as exc:  # pragma: no cover
        raise ReadError("python-docx is not installed. Run: pip install -r requirements.txt") from exc
    from docx.table import Table
    document = docx.Document(str(path))
    lines: list[str] = []
    for para in document.iter_inner_content():  # paragraphs and tables, in the order of the page
        if isinstance(para, Table):
            lines.extend(_table_rows(para))
            continue
        text = _words_in(para._p)
        if not text:
            continue
        # Keep Word's automatic list numbering visible as a hint for agendas.
        style = (para.style.name or "").lower() if para.style is not None else ""
        if "list" in style and not re.match(r"^\s*[\dA-Za-z]{1,3}[.)]", text):
            text = "- " + text
        lines.append(text)
        lines.extend(_words_in(p) for box in _boxes(para._p) for p in box.iter(_W + "p") if _words_in(p))
    return "\n".join(lines)


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MARKS_FOR = {_W + "tab": "\t", _W + "br": "\n", _W + "cr": "\n", _W + "noBreakHyphen": "-"}


def _is_fallback(element) -> bool:
    return isinstance(element.tag, str) and element.tag.endswith("}Fallback")


def _words_in(paragraph) -> str:
    """The text as it reads with tracked changes accepted: with what was added, without what was deleted or moved away.
    A text box inside the paragraph is left out."""
    def words(element) -> str:
        if element.tag == _W + "t":
            return element.text or ""
        if element.tag in _MARKS_FOR:
            return _MARKS_FOR[element.tag]
        if _is_fallback(element) or element.tag in (_W + "del", _W + "moveFrom", _W + "txbxContent", _W + "pPr"):
            return ""
        return "".join(map(words, element))
    return words(paragraph).strip()


def _boxes(paragraph) -> list:
    """The text boxes attached to a paragraph. Word often keeps a second copy for older programs."""
    return [box for box in paragraph.iter(_W + "txbxContent") if not any(map(_is_fallback, box.iterancestors()))]


def _table_rows(table) -> list[str]:
    lines = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            value = "\n".join(filter(None, (_words_in(p._p) for p in cell.paragraphs))).strip()
            if value and value not in cells:
                cells.append(value)
        if cells:
            lines.append(" | ".join(cells))
    return lines


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover
        raise ReadError("pypdf is not installed. Run: pip install -r requirements.txt") from exc
    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return "\n".join(pages)


def _tidy(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    blank = False
    for line in lines:
        if not line:
            if not blank and out:
                out.append("")
            blank = True
        else:
            out.append(line)
            blank = False
    return "\n".join(out).strip()
