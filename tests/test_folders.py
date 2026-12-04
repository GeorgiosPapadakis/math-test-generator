from pathlib import Path
from uuid import UUID

import pytest

from mt.bank.folders import ItemFolderError, asset_key, load_item, load_items

ID_1 = "00000000-0000-4000-8000-000000000001"
ID_2 = "00000000-0000-4000-8000-000000000002"


def make_item(
    folder: Path,
    *,
    item_id: str = ID_1,
    extra_yaml: str = "",
    body: str | None = "[FIXTURE] $x=1$\n",
    answer: str | None = None,
    assets: list[str] | None = None,
    category: str = "own",
) -> Path:
    folder.mkdir(parents=True)
    asset_list = "[" + ", ".join(assets or []) + "]"
    (folder / "item.yaml").write_text(
        f"id: {item_id}\n"
        "kind: proof\n"
        f"category: {category}\n"
        'sections: ["3.1"]\n'
        f"assets: {asset_list}\n"
        "source: test\n"
        "license: own\n"
        "status: published\n" + extra_yaml,
        encoding="utf-8",
    )
    if body is not None:
        (folder / "body.tex").write_text(body, encoding="utf-8")
    if answer is not None:
        (folder / "answer.tex").write_text(answer, encoding="utf-8")
    return folder


def problems_of(folder: Path) -> str:
    with pytest.raises(ItemFolderError) as exc:
        load_item(folder)
    text = str(exc.value)
    assert str(folder) in text  # every problem names its folder
    return text


def test_valid_folder_loads_body_and_answer(tmp_path: Path) -> None:
    loaded = load_item(make_item(tmp_path / "a", answer="QED\n"))
    assert loaded.item.body_latex == "[FIXTURE] $x=1$\n"
    assert loaded.item.answer_latex == "QED\n"
    assert loaded.item.assets == []
    assert loaded.asset_files == {}


def test_answer_is_optional(tmp_path: Path) -> None:
    assert load_item(make_item(tmp_path / "a")).item.answer_latex is None


def test_assets_become_object_keys_with_local_paths(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a", assets=["fig.png", "plot.pdf"])
    (folder / "fig.png").write_bytes(b"\x89PNG")
    (folder / "plot.pdf").write_bytes(b"%PDF")
    loaded = load_item(folder)
    expected = [f"items/{ID_1}/fig.png", f"items/{ID_1}/plot.pdf"]
    assert loaded.item.assets == expected
    assert loaded.asset_files == {
        expected[0]: folder / "fig.png",
        expected[1]: folder / "plot.pdf",
    }
    assert asset_key(UUID(ID_1), "fig.png") == expected[0]


def test_missing_item_yaml(tmp_path: Path) -> None:
    folder = tmp_path / "a"
    folder.mkdir()
    (folder / "body.tex").write_text("x", encoding="utf-8")
    assert "missing item.yaml" in problems_of(folder)


def test_missing_body(tmp_path: Path) -> None:
    assert "missing body.tex" in problems_of(make_item(tmp_path / "a", body=None))


def test_empty_body(tmp_path: Path) -> None:
    assert "body_latex" in problems_of(make_item(tmp_path / "a", body="   \n"))


@pytest.mark.parametrize("key", ["body_latex", "answer_latex"])
def test_text_inside_yaml_is_rejected(tmp_path: Path, key: str) -> None:
    folder = make_item(tmp_path / "a", extra_yaml=f"{key}: x\n")
    assert f"must not contain '{key}'" in problems_of(folder)


def test_invalid_yaml(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a")
    (folder / "item.yaml").write_text("id: [unclosed\n", encoding="utf-8")
    assert "cannot parse item.yaml" in problems_of(folder)


def test_yaml_not_a_mapping(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a")
    (folder / "item.yaml").write_text("- a\n- b\n", encoding="utf-8")
    assert "must be a mapping" in problems_of(folder)


def test_body_not_utf8(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a")
    (folder / "body.tex").write_bytes(b"\xff\xfe\x00")
    assert "not UTF-8" in problems_of(folder)


def test_schema_error_names_field(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a", extra_yaml="difficulty: 7\n")
    assert "difficulty" in problems_of(folder)


def test_answer_on_bank_category(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a", category="theme_2", answer="x\n")
    assert "answer_latex" in problems_of(folder)


def test_listed_asset_missing(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a", assets=["fig.png"])
    assert "'fig.png' is listed but missing" in problems_of(folder)


def test_unlisted_asset_file(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a")
    (folder / "fig.png").write_bytes(b"\x89PNG")
    assert "unexpected file 'fig.png'" in problems_of(folder)


def test_unexpected_subdirectory(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a")
    (folder / "sub").mkdir()
    assert "unexpected directory 'sub'" in problems_of(folder)


@pytest.mark.parametrize("name", ["fig.jpg", "../fig.png", "sub/fig.png"])
def test_bad_asset_names(tmp_path: Path, name: str) -> None:
    assert "asset" in problems_of(make_item(tmp_path / "a", assets=[f'"{name}"']))


def test_duplicate_asset_listing(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a", assets=["fig.png", "fig.png"])
    (folder / "fig.png").write_bytes(b"\x89PNG")
    assert "more than once" in problems_of(folder)


def test_assets_not_a_list(tmp_path: Path) -> None:
    folder = make_item(tmp_path / "a")
    text = (folder / "item.yaml").read_text(encoding="utf-8").replace("assets: []", "assets: 5")
    (folder / "item.yaml").write_text(text, encoding="utf-8")
    assert "'assets' must be a list" in problems_of(folder)


def test_not_a_directory(tmp_path: Path) -> None:
    with pytest.raises(ItemFolderError, match="not a directory"):
        load_item(tmp_path / "missing")


def test_load_items_sorted(tmp_path: Path) -> None:
    make_item(tmp_path / "b", item_id=ID_2)
    make_item(tmp_path / "a", item_id=ID_1)
    loaded = load_items(tmp_path)
    assert [li.folder.name for li in loaded] == ["a", "b"]


def test_load_items_collects_all_problems(tmp_path: Path) -> None:
    make_item(tmp_path / "a", body=None)
    make_item(tmp_path / "b", item_id=ID_2, extra_yaml="difficulty: 9\n")
    (tmp_path / "stray.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ItemFolderError) as exc:
        load_items(tmp_path)
    problems = exc.value.problems
    assert any("missing body.tex" in p for p in problems)
    assert any("difficulty" in p for p in problems)
    assert any("stray.txt" in p for p in problems)


def test_load_items_rejects_duplicate_ids(tmp_path: Path) -> None:
    make_item(tmp_path / "a")
    make_item(tmp_path / "b")
    with pytest.raises(ItemFolderError, match="duplicate id"):
        load_items(tmp_path)


def test_load_items_root_missing(tmp_path: Path) -> None:
    with pytest.raises(ItemFolderError, match="not a directory"):
        load_items(tmp_path / "missing")
