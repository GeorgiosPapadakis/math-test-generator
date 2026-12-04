"""Item-folder loader and validator (architecture section 8, MT-D19).

One folder per item:

    <item-slug>/
      item.yaml      every Item schema v1 field except body_latex and answer_latex
      body.tex       body_latex
      answer.tex     optional answer_latex
      <assets>       PNG or PDF files, listed by file name in item.yaml `assets`

The loader turns each listed file name into the object key
`items/<item_id>/<filename>` in `Item.assets`, and returns key -> local path
so that the import (MT-M2) can upload the files.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml
from pydantic import ValidationError

from mt.domain.item import Item

ITEM_FILE = "item.yaml"
BODY_FILE = "body.tex"
ANSWER_FILE = "answer.tex"
ASSET_SUFFIXES = frozenset({".png", ".pdf"})
_TEXT_IN_YAML = ("body_latex", "answer_latex")

Fail = Callable[[str], None]


class ItemFolderError(Exception):
    """One or more item folders are invalid. Each problem names its folder."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("\n".join(problems))


@dataclass(frozen=True)
class LoadedItem:
    item: Item
    folder: Path
    asset_files: dict[str, Path]  # object key -> local file


def asset_key(item_id: UUID, filename: str) -> str:
    return f"items/{item_id}/{filename}"


def load_item(folder: Path) -> LoadedItem:
    """Load and validate one item folder. Raise ItemFolderError with every problem found."""
    problems: list[str] = []

    def fail(msg: str) -> None:
        problems.append(f"{folder}: {msg}")

    if not folder.is_dir():
        raise ItemFolderError([f"{folder}: not a directory"])

    meta = _read_yaml(folder / ITEM_FILE, fail)
    body = _read_text(folder / BODY_FILE, fail, required=True)
    answer = _read_text(folder / ANSWER_FILE, fail, required=False)

    asset_names: list[str] = []
    if meta is not None:
        for key in _TEXT_IN_YAML:
            if key in meta:
                fail(f"{ITEM_FILE} must not contain '{key}'; use the .tex file")
        raw_assets = meta.get("assets", [])
        if isinstance(raw_assets, list) and all(isinstance(a, str) for a in raw_assets):
            asset_names = raw_assets
        else:
            fail("'assets' must be a list of file names")

    _check_folder_files(folder, asset_names, fail)

    if problems or meta is None or body is None:
        raise ItemFolderError(problems)

    data: dict[str, Any] = {**meta, "body_latex": body, "answer_latex": answer}
    try:
        item = Item.model_validate(data)
    except ValidationError as exc:
        for err in exc.errors():
            loc = ".".join(str(p) for p in err["loc"]) or "item"
            fail(f"{loc}: {err['msg']}")
        raise ItemFolderError(problems) from exc

    keys = {asset_key(item.id, name): folder / name for name in asset_names}
    item = item.model_copy(update={"assets": list(keys)})
    return LoadedItem(item=item, folder=folder, asset_files=keys)


def load_items(root: Path) -> list[LoadedItem]:
    """Load every item folder directly under `root`, sorted by folder name.

    Every subdirectory must be an item folder. Item ids must be unique.
    All problems in all folders are collected into one ItemFolderError.
    """
    if not root.is_dir():
        raise ItemFolderError([f"{root}: not a directory"])

    problems: list[str] = []
    loaded: list[LoadedItem] = []
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            problems.append(f"{entry}: unexpected file; only item folders belong here")
            continue
        try:
            loaded.append(load_item(entry))
        except ItemFolderError as exc:
            problems.extend(exc.problems)

    seen: dict[UUID, Path] = {}
    for li in loaded:
        if li.item.id in seen:
            problems.append(f"{li.folder}: duplicate id {li.item.id} (also in {seen[li.item.id]})")
        else:
            seen[li.item.id] = li.folder

    if problems:
        raise ItemFolderError(problems)
    return loaded


def _read_yaml(path: Path, fail: Fail) -> dict[str, Any] | None:
    if not path.is_file():
        fail(f"missing {path.name}")
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        fail(f"cannot parse {path.name}: {exc}")
        return None
    if not isinstance(data, dict):
        fail(f"{path.name} must be a mapping")
        return None
    return data


def _read_text(path: Path, fail: Fail, *, required: bool) -> str | None:
    if not path.is_file():
        if required:
            fail(f"missing {path.name}")
        return None
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        fail(f"{path.name} is not UTF-8: {exc}")
        return None


def _check_folder_files(folder: Path, asset_names: list[str], fail: Fail) -> None:
    for name in asset_names:
        if Path(name).name != name or name in {".", ".."}:
            fail(f"asset '{name}' must be a plain file name in the item folder")
        elif Path(name).suffix not in ASSET_SUFFIXES:
            fail(f"asset '{name}' must be PNG or PDF")
        elif not (folder / name).is_file():
            fail(f"asset '{name}' is listed but missing")
    if len(set(asset_names)) != len(asset_names):
        fail("'assets' lists a file more than once")

    expected = {ITEM_FILE, BODY_FILE, ANSWER_FILE, *asset_names}
    for entry in sorted(folder.iterdir()):
        if entry.name not in expected:
            kind = "directory" if entry.is_dir() else "file"
            fail(f"unexpected {kind} '{entry.name}'; list assets in {ITEM_FILE}")
