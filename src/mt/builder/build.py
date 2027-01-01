"""Build `exam.tex` and `key.tex` from a selection (architecture section 3, D1, D11).

Pure: the inputs are the `Selection`, the selected `Item`s and the exam metadata; the
templates are package data. Plain-text values (the metadata) are escaped; item bodies
and answers are LaTeX fragments and go in unchanged, each inside an `mtitem`
environment that sets `\\graphicspath` to the item's asset folder `items/<id>/`.
The asset list holds the object keys of every selected item (MT-D28), which are also
their paths in the worker bundle.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from importlib.resources import files
from uuid import UUID

from mt.builder.escape import escape_text
from mt.builder.layout import LIST_LABELS, TB1_LAYOUT, ExamLayout, Part, PartStyle
from mt.domain import Item, Selection

_MARKER = re.compile(r"^% MT:CONTENT$", re.MULTILINE)
EXAM_TEMPLATE = "exam.tex"
KEY_TEMPLATE = "key.tex"
KEY_TITLE = "Λύσεις για τον καθηγητή"


class BuildError(Exception):
    """The selection does not fit the layout or names an unknown item."""


@dataclass(frozen=True)
class ExamMeta:
    """Plain-text header fields. All of them are escaped."""

    title: str = "Διαγώνισμα"
    course: str = "Άλγεβρα Α΄ Λυκείου"
    chapters: Sequence[str] = field(default_factory=tuple)
    school: str | None = None
    date: str | None = None

    def info_line(self) -> str:
        parts: list[str] = []
        if self.chapters:
            # Chapter code "E" (ASCII, MT-D26) is the introductory chapter Ε.
            shown = ", ".join("Ε" if c == "E" else c for c in self.chapters)
            parts.append(f"Κεφ. {shown}")
        parts.extend(p for p in (self.school, self.date) if p)
        return " — ".join(parts)


@dataclass(frozen=True)
class BuiltExam:
    exam_tex: str
    key_tex: str
    assets: tuple[str, ...]  # object keys in the `assets` bucket, sorted


def load_template(name: str) -> str:
    return files("mt.builder").joinpath("templates", name).read_text(encoding="utf-8")


def fill(template: str, content: str) -> str:
    if len(_MARKER.findall(template)) != 1:
        raise BuildError("template must contain the line '% MT:CONTENT' exactly once")
    # A function as replacement: backslashes in the content stay as they are.
    return _MARKER.sub(lambda _: content, template)


def build(
    selection: Selection,
    items: Iterable[Item],
    meta: ExamMeta,
    layout: ExamLayout = TB1_LAYOUT,
) -> BuiltExam:
    by_id = {item.id: item for item in items}
    slots = _slots(selection, layout)
    chosen = [_item(by_id, i) for ids in slots.values() for i in ids]

    exam = [_header(meta.title, meta)]
    key = [_header(f"{meta.title}: {KEY_TITLE}", meta)]
    for theme in layout:
        exam.append(f"\\mttheme{{{theme.heading}}}")
        key.append(f"\\mttheme{{{theme.heading}}}")
        for part in theme.parts:
            part_items = [by_id[i] for i in slots[part.slot]]
            exam.append(_part(part, part_items, answers=False))
            key.append(_part(part, part_items, answers=True))

    assets = tuple(sorted({key for item in chosen for key in item.assets}))
    return BuiltExam(
        exam_tex=fill(load_template(EXAM_TEMPLATE), "\n".join(exam)),
        key_tex=fill(load_template(KEY_TEMPLATE), "\n".join(key)),
        assets=assets,
    )


def _slots(selection: Selection, layout: ExamLayout) -> dict[str, tuple[UUID, ...]]:
    slots = {s.slot: s.item_ids for s in selection.slots}
    parts = [p for theme in layout for p in theme.parts]
    names = [p.slot for p in parts]
    if sorted(names) != sorted(slots):
        raise BuildError(f"selection slots {sorted(slots)} do not match the layout {names}")
    for part in parts:
        count = len(slots[part.slot])
        if part.style is PartStyle.SINGLE and count != 1:
            raise BuildError(f"slot {part.slot} needs exactly 1 item, got {count}")
        if part.style is PartStyle.TRUE_FALSE_LIST and not 1 <= count <= len(LIST_LABELS):
            raise BuildError(f"slot {part.slot} needs 1-{len(LIST_LABELS)} items, got {count}")
    return slots


def _item(by_id: dict[UUID, Item], item_id: UUID) -> Item:
    try:
        return by_id[item_id]
    except KeyError:
        raise BuildError(f"selected item {item_id} is not among the given items") from None


def _header(title: str, meta: ExamMeta) -> str:
    title, course, info = (escape_text(t) for t in (title, meta.course, meta.info_line()))
    return f"\\mtheader{{{title}}}{{{course}}}{{{info}}}"


def _fragment(item: Item, latex: str) -> str:
    return f"\\begin{{mtitem}}{{{item.id}}}\n{latex.strip()}\n\\end{{mtitem}}"


def _key_entry(item: Item) -> str:
    # D11: until TB-8 the key shows only stored (own) answers.
    if item.answer_latex is None or not item.answer_latex.strip():
        return "\\mtnosolution"
    return _fragment(item, item.answer_latex)


def _part(part: Part, items: list[Item], *, answers: bool) -> str:
    lines: list[str] = []
    if part.label is not None:
        lines.append(f"\\mtlabel{{{escape_text(part.label)}}}")
    if part.style is PartStyle.TRUE_FALSE_LIST:
        if not answers:
            lines.append("\\mttfintro")
        lines.append("\\begin{mtlist}")
        for label, item in zip(LIST_LABELS, items, strict=False):
            entry = _key_entry(item) if answers else _fragment(item, item.body_latex)
            lines.append(f"\\item[{label})]\n{entry}")
        lines.append("\\end{mtlist}")
    else:
        (item,) = items
        lines.append(_key_entry(item) if answers else _fragment(item, item.body_latex))
    lines.append(f"\\mtpoints{{{part.points}}}")
    return "\n".join(lines)
