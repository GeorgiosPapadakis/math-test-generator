"""`mt.builder`: layout, escaping, exam and key content (pure unit tests)."""

import re
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt.builder import (
    TB1_LAYOUT,
    BuildError,
    BuiltExam,
    ExamMeta,
    Part,
    PartStyle,
    build,
    escape_text,
)
from mt.builder.build import fill, load_template
from mt.builder.escape import SPECIAL_CHARS
from mt.domain import TB1_EXAM, Constraints, Selection, SlotSelection, Theme
from mt.selector import select
from tests.factories import full_bank, make_item

# --- layout ---------------------------------------------------------------------------


def test_layout_covers_every_slot_once_and_totals_100() -> None:
    parts = [p for theme in TB1_LAYOUT for p in theme.parts]
    assert sorted(p.slot for p in parts) == sorted(s.name for s in TB1_EXAM.slots)
    assert sum(p.points for p in parts) == 100
    assert [t.theme for t in TB1_LAYOUT] == [Theme.A, Theme.B, Theme.C, Theme.D]


def test_theme_a_has_no_definition_part() -> None:
    # Decided with the Master: Α1 proof 10, Α2 Σωστό-Λάθος 15 (no ορισμός in MT-M3).
    assert TB1_LAYOUT[0].parts == (
        Part("Α1", "A-proof", 10),
        Part("Α2", "A-objective", 15, PartStyle.TRUE_FALSE_LIST),
    )


# --- escaping -------------------------------------------------------------------------

_ESCAPES = re.compile(r"\\textbackslash\{\}|\\textasciicircum\{\}|\\textasciitilde\{\}|\\[{}$&#%_]")


@given(st.text())
def test_escaped_text_has_no_bare_special_character(text: str) -> None:
    rest = _ESCAPES.sub("", escape_text(text))
    assert not (set(rest) & SPECIAL_CHARS)
    assert not any(ord(c) < 32 or c == "\x7f" for c in rest)


def test_escape_examples() -> None:
    assert escape_text(r"50% & $x_1$ #2 {a} ~ ^ \ ") == (
        r"50\% \& \$x\_1\$ \#2 \{a\} \textasciitilde{} \textasciicircum{} \textbackslash{} "
    )
    assert escape_text("α\nβ\tγ\x00δ") == "α β γδ"
    assert escape_text("Ελληνικά, «εισαγωγικά»") == "Ελληνικά, «εισαγωγικά»"


def test_control_escaping_is_needed() -> None:
    # The property above can fail: unescaped text keeps its special characters.
    assert set("50% & $x$") & SPECIAL_CHARS


# --- build ----------------------------------------------------------------------------

BANK = full_bank("3")
SELECTION = select(Constraints(chapters=["3"]), BANK, seed=7)


def built(meta: ExamMeta | None = None) -> BuiltExam:
    return build(SELECTION, BANK, meta or ExamMeta(chapters=("3",)))


def body_of(tex: str) -> str:
    """The document body: what the builder inserted, without the template preamble."""
    return tex.split("\\begin{document}", 1)[1]


def test_build_is_deterministic() -> None:
    assert built() == built()


def test_every_selected_body_appears_in_layout_order() -> None:
    exam = built().exam_tex
    by_slot = {s.slot: s.item_ids for s in SELECTION.slots}
    layout_order = [i for p in ("A-proof", "A-objective", "B", "C", "D") for i in by_slot[p]]
    positions = [exam.index(f"\\begin{{mtitem}}{{{i}}}") for i in layout_order]
    assert positions == sorted(positions)
    for item in BANK:
        assert (item.body_latex in exam) == (item.id in SELECTION.item_ids)


def test_exam_structure_and_points() -> None:
    exam = built().exam_tex
    assert exam.startswith("% Exam template")
    assert "% MT:CONTENT\n" not in exam
    body = body_of(exam)
    assert re.findall(r"\\mttheme\{(\w)\}", body) == ["Α", "Β", "Γ", "Δ"]
    assert re.findall(r"\\mtpoints\{(\d+)\}", body) == ["10", "15", "25", "25", "25"]
    assert re.findall(r"\\mtlabel\{(\w+)\}", body) == ["Α1", "Α2"]
    assert re.findall(r"\\item\[(\w+)\)\]", body) == ["α", "β", "γ", "δ", "ε"]
    assert body.count("\\mttfintro") == 1


def test_metadata_is_escaped_in_both_files() -> None:
    meta = ExamMeta(title="Τεστ #1 & 50%", chapters=("E", "3"), school="Λύκειο_Α", date="1/2")
    result = built(meta)
    header = r"\mtheader{Τεστ \#1 \& 50\%}{Άλγεβρα Α΄ Λυκείου}{Κεφ. Ε, 3 — Λύκειο\_Α — 1/2}"
    assert header in result.exam_tex
    key_title = r"\mtheader{Τεστ \#1 \& 50\%: Λύσεις για τον καθηγητή}"
    assert key_title in result.key_tex


def test_empty_info_line() -> None:
    assert r"\mtheader{Διαγώνισμα}{Άλγεβρα Α΄ Λυκείου}{}" in built(ExamMeta()).exam_tex


def test_no_chapters_omits_the_chapter_label() -> None:
    # ExamMeta.chapters defaults to empty (deviation from A4): no bare "Κεφ." then.
    result = built(ExamMeta(school="Λύκειο", date="1/2"))
    for tex in (result.exam_tex, result.key_tex):
        assert "{Λύκειο — 1/2}" in tex
        assert "Κεφ." not in tex


def test_key_shows_own_answers_and_no_solution_otherwise() -> None:
    bank = [
        make_item(1, kind="proof", answer_latex="Απόδειξη: $a=b$."),
        *(make_item(10 + i, kind="true_false", answer_latex="Σωστό.") for i in range(4)),
        make_item(20, kind="true_false", answer_latex="   "),
        make_item(30, kind="exercise", category="theme_2"),
        make_item(31, kind="exercise", category="theme_4", difficulty=1),
        make_item(32, kind="exercise", category="theme_4", difficulty=3),
    ]
    selection = select(Constraints(chapters=["3"]), bank, seed=1)
    key = body_of(build(selection, bank, ExamMeta()).key_tex)
    assert "Απόδειξη: $a=b$." in key
    assert key.count("Σωστό.") == 4
    # Blank answer on one Σ-Λ item, no answer on B, C and D (bank items, D11).
    assert key.count("\\mtnosolution") == 1 + 3
    assert "\\mttfintro" not in key
    for item in bank:
        assert item.body_latex not in key


def test_assets_are_the_sorted_union_of_selected_items() -> None:
    fig = make_item(
        99,
        kind="exercise",
        category="theme_2",
        assets=["items/00000000-0000-0000-0000-000000000063/b.png", "items/x/a.pdf"],
    )
    bank = [i for i in BANK if i.category.value != "theme_2"] + [fig]
    selection = select(Constraints(chapters=["3"]), bank, seed=3)
    result = build(selection, bank, ExamMeta())
    assert result.assets == tuple(sorted(fig.assets))
    assert f"\\begin{{mtitem}}{{{fig.id}}}" in result.exam_tex


def test_no_assets() -> None:
    assert built().assets == ()


# --- errors ---------------------------------------------------------------------------


def test_unknown_item_id() -> None:
    with pytest.raises(BuildError, match="not among the given items"):
        build(SELECTION, BANK[1:], ExamMeta())


def replace_slot(name: str, ids: tuple[UUID, ...]) -> Selection:
    slots = tuple(
        SlotSelection(slot=s.slot, theme=s.theme, item_ids=ids) if s.slot == name else s
        for s in SELECTION.slots
    )
    return Selection(seed=SELECTION.seed, slots=slots)


def test_single_part_needs_exactly_one_item() -> None:
    with pytest.raises(BuildError, match="slot B needs exactly 1 item, got 2"):
        build(replace_slot("B", (BANK[0].id, BANK[1].id)), BANK, ExamMeta())


def test_list_part_bounds() -> None:
    with pytest.raises(BuildError, match="slot A-objective needs 1-10 items, got 0"):
        build(replace_slot("A-objective", ()), BANK, ExamMeta())


def test_slots_must_match_the_layout() -> None:
    short = Selection(seed=1, slots=SELECTION.slots[:-1])
    with pytest.raises(BuildError, match="do not match the layout"):
        build(short, BANK, ExamMeta())


def test_template_marker_must_appear_once() -> None:
    template = load_template("exam.tex")
    assert fill(template, "X").count("\nX\n") == 1
    with pytest.raises(BuildError):
        fill(template.replace("% MT:CONTENT\n", ""), "X")
    with pytest.raises(BuildError):
        fill(template + "% MT:CONTENT\n", "X")


def test_fill_keeps_backslashes() -> None:
    assert r"\textbf{\1 \g<0>}" in fill("a\n% MT:CONTENT\nb", r"\textbf{\1 \g<0>}")
