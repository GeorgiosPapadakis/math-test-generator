"""LaTeX exam and key building (pure core, architecture section 3).

`build(selection, items, meta)` returns `exam.tex`, `key.tex` and the asset keys.
Dependency rule (MT-D22): this package imports no I/O module.
"""

from mt.builder.build import BuildError, BuiltExam, ExamMeta, build
from mt.builder.escape import escape_text
from mt.builder.layout import TB1_LAYOUT, ExamLayout, Part, PartStyle, ThemeLayout

__all__ = [
    "TB1_LAYOUT",
    "BuildError",
    "BuiltExam",
    "ExamLayout",
    "ExamMeta",
    "Part",
    "PartStyle",
    "ThemeLayout",
    "build",
    "escape_text",
]
