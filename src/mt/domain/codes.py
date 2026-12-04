"""Chapter and section codes (MT-D14).

A chapter code is `E` (the introductory chapter Ε, written in ASCII) or a
positive integer. A section code is `<chapter>.<n>`, for example `E.2` or `3.1`.
The JSON Schema file for Constraints v1 uses the same patterns.
"""

from typing import Annotated

from pydantic import StringConstraints

CHAPTER_PATTERN = r"^(E|[1-9][0-9]*)$"
SECTION_PATTERN = r"^(E|[1-9][0-9]*)\.[1-9][0-9]*$"

ChapterCode = Annotated[str, StringConstraints(pattern=CHAPTER_PATTERN)]
SectionCode = Annotated[str, StringConstraints(pattern=SECTION_PATTERN)]


def chapter_of(section: str) -> str:
    """Return the chapter code of a valid section code."""
    return section.split(".", 1)[0]
