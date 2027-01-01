"""Golden test on a Greek-and-math stress document (MT-M3 Verify line, MT-R2, ADR-0001).

The stress document goes into the builder's exam template, so the production preamble
and fonts are tested. Checks: exact page count, hand-written phrases per page in order,
and no missing glyph in the XeLaTeX log. Controls show that each check can fail.
"""

from pathlib import Path

import pytest

from mt.builder import ExamMeta, build
from mt.builder.build import fill, load_template
from mt.domain import Constraints
from mt.render import HttpRenderer, RenderResult
from mt.selector import select
from tests.factories import full_bank
from tests.pdf_helpers import (
    compact,
    missing_glyphs,
    missing_phrases,
    page_count,
    pages_text,
    pdf_text,
    read_expected,
)

GOLDEN = Path(__file__).resolve().parent / "golden"

pytestmark = pytest.mark.integration


def compile_in_template(renderer: HttpRenderer, content: str) -> RenderResult:
    return renderer.compile(fill(load_template("exam.tex"), content), {})


@pytest.fixture(scope="module")
def stress(renderer: HttpRenderer) -> RenderResult:
    return compile_in_template(renderer, (GOLDEN / "stress.tex").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def expected() -> dict[int, list[str]]:
    return read_expected((GOLDEN / "stress.expected.txt").read_text(encoding="utf-8"))


def test_stress_page_count(stress: RenderResult, expected: dict[int, list[str]]) -> None:
    assert page_count(stress.pdf) == len(expected) == 2


def test_stress_text_per_page(stress: RenderResult, expected: dict[int, list[str]]) -> None:
    pages = pages_text(stress.pdf)
    for number, phrases in expected.items():
        assert missing_phrases(pages[number - 1], phrases) == [], f"page {number}"


def test_stress_has_no_missing_glyph(stress: RenderResult) -> None:
    assert "Missing character" not in stress.console
    assert missing_glyphs(stress.log) == []


# --- controls ---------------------------------------------------------------------------


def test_control_missing_glyph_is_reported(renderer: HttpRenderer) -> None:
    # Libertinus has no CJK glyphs: the log check must catch it.
    result = compile_in_template(renderer, "Δοκιμή 漢字.")
    assert len(missing_glyphs(result.log)) == 2


def test_control_wrong_or_reordered_phrase_fails(
    stress: RenderResult, expected: dict[int, list[str]]
) -> None:
    page_1 = pages_text(stress.pdf)[0]
    assert missing_phrases(page_1, ["Τόνοι: ά έ ή ί ό ύ ώ και Α Ε Η Ι Ο Υ Ω."]) != []
    assert missing_phrases(page_1, list(reversed(expected[1]))) != []
    assert missing_phrases(pages_text(stress.pdf)[1], expected[1]) != []


def test_expected_file_format_errors() -> None:
    with pytest.raises(ValueError):
        read_expected("a phrase before any page\n== page 1\n")


# --- escaping round trip ----------------------------------------------------------------


def test_escaped_metadata_prints_exactly(renderer: HttpRenderer) -> None:
    title = r"Τεστ 50% & $x_1$ #2 {a} ~ ^ \ τέλος"
    bank = full_bank("3")
    selection = select(Constraints(chapters=["3"]), bank, seed=1)
    exam = build(selection, bank, ExamMeta(title=title, school="Λύκειο_Α & Β")).exam_tex
    text = pdf_text(renderer.compile(exam, {}).pdf)
    assert compact(title) in text
    assert compact("Λύκειο_Α & Β") in text
