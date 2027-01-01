"""PDF text checks for the golden and render tests (ADR-0001: text and page count, no bytes).

Text is extracted with pypdf, then NFKC-normalised (unicode-math italics such as 𝑥 become
x; ℝ becomes R) and stripped of all whitespace, because line breaks and spaces around
math differ between extractions. Missing glyphs are read from the XeLaTeX log.
"""

import io
import re
import unicodedata

from pypdf import PdfReader

_MISSING = re.compile(r"^Missing character: There is no .*$", re.MULTILINE)


def compact(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).split())


def pages_text(pdf: bytes) -> list[str]:
    """Compact text per page."""
    return [compact(page.extract_text()) for page in PdfReader(io.BytesIO(pdf)).pages]


def pdf_text(pdf: bytes) -> str:
    return "".join(pages_text(pdf))


def page_count(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


def image_count(pdf: bytes) -> int:
    return sum(len(page.images) for page in PdfReader(io.BytesIO(pdf)).pages)


def missing_glyphs(log: str) -> list[str]:
    return _MISSING.findall(log)


def missing_phrases(text: str, phrases: list[str]) -> list[str]:
    """Phrases (compacted) that do not appear in `text` in the given order."""
    missing: list[str] = []
    pos = 0
    for phrase in phrases:
        found = text.find(compact(phrase), pos)
        if found < 0:
            missing.append(phrase)
        else:
            pos = found + len(compact(phrase))
    return missing


def read_expected(text: str) -> dict[int, list[str]]:
    """Parse an expected-phrases file: `== page N` headers, one phrase per line, `#` comments."""
    pages: dict[int, list[str]] = {}
    current: list[str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("== page "):
            current = pages.setdefault(int(line.removeprefix("== page ")), [])
        elif current is None:
            raise ValueError(f"phrase before the first page header: {line!r}")
        else:
            current.append(line)
    return pages
