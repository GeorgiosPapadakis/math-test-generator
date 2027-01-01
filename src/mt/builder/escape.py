"""Escaping of plain text for LaTeX (architecture section 3: every inserted plain-text
value is escaped). Item bodies and answers are LaTeX fragments and are never escaped.
"""

import unicodedata

_SPECIAL = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "_": r"\_",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
}
SPECIAL_CHARS = frozenset(_SPECIAL)


def escape_text(text: str) -> str:
    """Plain text -> LaTeX that prints exactly that text.

    Line breaks and tabs become spaces; other control characters are dropped.
    """
    out: list[str] = []
    for ch in text:
        if ch in "\r\n\t":
            out.append(" ")
        elif unicodedata.category(ch) == "Cc":
            continue
        else:
            out.append(_SPECIAL.get(ch, ch))
    return "".join(out)
