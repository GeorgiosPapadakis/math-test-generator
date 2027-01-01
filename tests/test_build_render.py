"""Builder output compiled by the real worker (D1, D10, D11; MT-M3 Verify line: figure).

The exam and key built from the fixtures compile, and their text holds every selected
item. The figure fixture compiles with its PNG taken from object storage, and a
control shows that the same exam fails without the asset in the bundle.
"""

import re
from typing import TYPE_CHECKING

import pytest

from mt.bank.folders import LoadedItem, load_items
from mt.builder import ExamMeta, build
from mt.domain import Constraints, Item, Theme
from mt.render import HttpRenderer, RenderError, fetch_assets
from mt.selector import select
from mt.storage import S3ObjectStore
from tests.conftest import FIXTURE_ITEMS
from tests.pdf_helpers import compact, image_count, missing_glyphs, page_count, pdf_text

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

pytestmark = pytest.mark.integration

FIGURE_FOLDER = "ch2-theme2-fig-01"


@pytest.fixture(scope="module")
def loaded() -> list[LoadedItem]:
    return load_items(FIXTURE_ITEMS)


def text_before_math(latex: str) -> str:
    """The plain words that open a fixture body, up to its first `$` or command."""
    return re.split(r"[$\\]", latex, maxsplit=1)[0]


def test_exam_and_key_compile_with_every_selected_item(
    renderer: HttpRenderer, loaded: list[LoadedItem]
) -> None:
    items = [li.item for li in loaded]
    selection = select(Constraints(chapters=["3"]), items, seed=42)
    built = build(selection, items, ExamMeta(chapters=("3",)))
    assert built.assets == ()

    exam = renderer.compile(built.exam_tex, {})
    key = renderer.compile(built.key_tex, {})
    exam_text, key_text = pdf_text(exam.pdf), pdf_text(key.pdf)
    assert page_count(exam.pdf) >= 1
    assert page_count(key.pdf) >= 1
    assert missing_glyphs(exam.log) == missing_glyphs(key.log) == []

    by_id: dict[object, Item] = {i.id: i for i in items}
    for item_id in selection.item_ids:
        item = by_id[item_id]
        assert compact(text_before_math(item.body_latex)) in exam_text, item_id
        if item.answer_latex:
            assert compact(text_before_math(item.answer_latex)) in key_text, item_id
    # Θέμα Β, Γ, Δ are bank-category items without answers (D11).
    assert key_text.count(compact("Δεν υπάρχει επαληθευμένη λύση.")) >= 3
    assert compact("Μονάδες 25") in exam_text


@pytest.fixture
def figure(loaded: list[LoadedItem]) -> LoadedItem:
    (fig,) = [li for li in loaded if li.folder.name == FIGURE_FOLDER]
    return fig


def test_figure_fixture_compiles_with_its_png(
    renderer: HttpRenderer,
    loaded: list[LoadedItem],
    figure: LoadedItem,
    s3: "S3Client",
    bucket: str,
) -> None:
    store = S3ObjectStore(s3, bucket)
    for key, path in figure.asset_files.items():
        store.put(key, path.read_bytes(), "image/png")

    items = [li.item for li in loaded]
    constraints = Constraints(chapters=["2"], pin_items={Theme.B: [figure.item.id]})
    selection = select(constraints, items, seed=1)
    built = build(selection, items, ExamMeta(chapters=("2",)))
    assert built.assets == tuple(figure.item.assets)

    result = renderer.compile(built.exam_tex, fetch_assets(store, built.assets))
    assert image_count(result.pdf) == 1
    assert compact(text_before_math(figure.item.body_latex)) in pdf_text(result.pdf)
    assert "number-line.png" in result.log  # graphicx loaded the file from the bundle


def test_control_figure_exam_fails_without_the_asset(
    renderer: HttpRenderer, loaded: list[LoadedItem], figure: LoadedItem
) -> None:
    items = [li.item for li in loaded]
    constraints = Constraints(chapters=["2"], pin_items={Theme.B: [figure.item.id]})
    built = build(select(constraints, items, seed=1), items, ExamMeta())
    with pytest.raises(RenderError) as exc:
        renderer.compile(built.exam_tex, {})
    assert exc.value.kind == "compile_error"
    assert "number-line.png" in exc.value.log
