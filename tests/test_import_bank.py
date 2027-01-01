"""`mt import-bank` and `mt.bank.importer` (integration, except the URI parser).

The first test is the MT-M2 Verify line: importing the fixtures twice gives the
same row count.
"""

import shutil
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

import pytest
from sqlalchemy import URL, Engine, func, select, text
from sqlalchemy.orm import Session

from mt.bank.folders import load_items
from mt.bank.importer import BankImportError, import_items, load_source, parse_s3_uri
from mt.bank.models import ItemRow, ItemStatusEventRow
from mt.bank.repository import ItemRepository
from mt.cli import main
from mt.storage import S3ObjectStore
from tests.conftest import FIXTURE_ITEMS, recreate_database

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

FIG_ID = "00000000-0000-4000-8000-0000000000f1"


def counts(engine: Engine) -> tuple[int, int]:
    with Session(engine) as s:
        items = s.scalar(select(func.count()).select_from(ItemRow))
        events = s.scalar(select(func.count()).select_from(ItemStatusEventRow))
    return items or 0, events or 0


def use_test_db(monkeypatch: pytest.MonkeyPatch, url: URL) -> None:
    monkeypatch.setenv("MT_DATABASE_URL", url.render_as_string(hide_password=False))


def item_with_figure(root: Path) -> Path:
    folder = root / "fig-item"
    folder.mkdir(parents=True)
    (folder / "item.yaml").write_text(
        f'id: {FIG_ID}\nkind: exercise\ncategory: theme_2\nsections: ["2.1"]\n'
        "assets: [fig.png]\nsource: test\nlicense: own\nstatus: published\n",
        encoding="utf-8",
    )
    (folder / "body.tex").write_text("[FIXTURE] see figure\n", encoding="utf-8")
    (folder / "fig.png").write_bytes(b"\x89PNG fake")
    return folder


def fixtures_without_assets(dest: Path) -> Path:
    """The fixtures minus items with assets (28 items).

    The CLI uploads assets to the real `assets` bucket, before the database transaction
    (MT-D31), so CLI tests must not see the figure fixture (MT-M3).
    """
    with_assets = {li.folder.name for li in load_items(FIXTURE_ITEMS) if li.item.assets}
    shutil.copytree(FIXTURE_ITEMS, dest, ignore=lambda _dir, names: with_assets & set(names))
    return dest


# --- the Verify line --------------------------------------------------------------


@pytest.mark.integration
def test_import_fixtures_twice_same_row_count(
    session: Session,
    engine: Engine,
    test_db_url: URL,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    use_test_db(monkeypatch, test_db_url)
    source = str(fixtures_without_assets(tmp_path / "items"))

    assert main(["import-bank", source]) == 0
    first = counts(engine)
    assert "28 item(s): 28 inserted, 0 updated, 0 unchanged, 0 skipped" in capsys.readouterr().out

    assert main(["import-bank", source]) == 0
    assert "28 item(s): 0 inserted, 0 updated, 28 unchanged, 0 skipped" in capsys.readouterr().out
    assert counts(engine) == first == (28, 28)


# --- importer paths ---------------------------------------------------------------


@pytest.mark.integration
def test_assets_are_uploaded(session: Session, s3: "S3Client", bucket: str, tmp_path: Path) -> None:
    item_with_figure(tmp_path)
    store = S3ObjectStore(s3, bucket)
    summary = import_items(load_items(tmp_path), session, store, "giorgos")
    key = f"items/{FIG_ID}/fig.png"
    assert summary.assets_uploaded == 1
    assert store.get(key) == b"\x89PNG fake"
    assert s3.head_object(Bucket=bucket, Key=key)["ContentType"] == "image/png"
    got = ItemRepository(session).get(UUID(FIG_ID))
    assert got is not None
    assert got.assets == [key]


@pytest.mark.integration
def test_changed_item_is_updated(
    session: Session, engine: Engine, s3: "S3Client", bucket: str, tmp_path: Path
) -> None:
    root = tmp_path / "items"
    shutil.copytree(FIXTURE_ITEMS, root)
    store = S3ObjectStore(s3, bucket)
    import_items(load_items(root), session, store, "giorgos")

    body = root / "ch2-proof-01" / "body.tex"
    body.write_text(body.read_text(encoding="utf-8") + "% edited\n", encoding="utf-8")
    summary = import_items(load_items(root), session, store, "giorgos")
    assert summary.line().startswith(
        "import-bank: 29 item(s): 0 inserted, 1 updated, 28 unchanged, 0 skipped;"
    )
    assert counts(engine) == (29, 29)


@pytest.mark.integration
def test_non_published_items_are_skipped_untouched(
    session: Session, s3: "S3Client", bucket: str, tmp_path: Path
) -> None:
    folder = item_with_figure(tmp_path)
    store = S3ObjectStore(s3, bucket)
    import_items(load_items(tmp_path), session, store, "giorgos")
    with session.begin():
        session.execute(text("UPDATE items SET status = 'retired' WHERE id = :i"), {"i": FIG_ID})
    key = f"items/{FIG_ID}/fig.png"
    s3.delete_object(Bucket=bucket, Key=key)
    (folder / "body.tex").write_text("[FIXTURE] changed\n", encoding="utf-8")

    summary = import_items(load_items(tmp_path), session, store, "giorgos")

    assert summary.line() == (
        "import-bank: 1 item(s): 0 inserted, 0 updated, 0 unchanged,"
        " 1 skipped (status: retired 1); 0 asset file(s) uploaded"
    )
    got = ItemRepository(session).get(UUID(FIG_ID))
    assert got is not None
    assert got.body_latex == "[FIXTURE] see figure\n"
    assert not store.exists(key)  # the skipped item's asset was not re-uploaded


@pytest.mark.integration
def test_import_from_s3_prefix(
    session: Session, s3: "S3Client", bucket: str, tmp_path: Path
) -> None:
    for path in FIXTURE_ITEMS.rglob("*"):
        if path.is_file():
            key = f"bank/{path.relative_to(FIXTURE_ITEMS).as_posix()}"
            s3.put_object(Bucket=bucket, Key=key, Body=path.read_bytes())

    loaded = load_source(f"s3://{bucket}/bank", s3, tmp_path / "work")
    assert len(loaded) == 29
    assert [li.item for li in loaded] == [li.item for li in load_items(FIXTURE_ITEMS)]
    summary = import_items(loaded, session, S3ObjectStore(s3, bucket), "giorgos")
    assert summary.line().startswith("import-bank: 29 item(s): 29 inserted")


@pytest.mark.integration
def test_empty_s3_prefix_fails(s3: "S3Client", bucket: str, tmp_path: Path) -> None:
    with pytest.raises(BankImportError, match="no objects"):
        load_source(f"s3://{bucket}/nothing-here", s3, tmp_path)


# --- CLI errors -------------------------------------------------------------------


@pytest.mark.integration
def test_invalid_folder_imports_nothing(
    session: Session,
    engine: Engine,
    test_db_url: URL,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    use_test_db(monkeypatch, test_db_url)
    root = tmp_path / "items"
    shutil.copytree(FIXTURE_ITEMS, root)
    (root / "ch3-proof-01" / "body.tex").unlink()

    assert main(["import-bank", str(root)]) == 1
    err = capsys.readouterr().err
    assert "IMPORT ERROR" in err
    assert "missing body.tex" in err
    assert "nothing imported" in err
    assert counts(engine) == (0, 0)


@pytest.mark.integration
def test_subject_comes_from_env(
    session: Session,
    test_db_url: URL,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_test_db(monkeypatch, test_db_url)
    monkeypatch.setenv("MT_IMPORT_SUBJECT", "tester")
    # A fixture item without assets: the CLI writes to the real `assets` bucket.
    shutil.copytree(FIXTURE_ITEMS / "ch2-proof-01", tmp_path / "ch2-proof-01")
    (item_id,) = [li.item.id for li in load_items(tmp_path)]
    assert main(["import-bank", str(tmp_path)]) == 0
    events = ItemRepository(session).status_events(item_id)
    assert [e.subject for e in events] == ["tester"]


@pytest.mark.integration
def test_missing_tables_give_a_hint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    use_test_db(monkeypatch, recreate_database("mt_test_empty"))
    assert main(["import-bank", str(fixtures_without_assets(tmp_path / "items"))]) == 1
    assert "alembic upgrade head" in capsys.readouterr().err


@pytest.mark.integration
def test_unreachable_database_fails_cleanly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setenv("MT_DATABASE_URL", "postgresql+psycopg://mt:x@127.0.0.1:1/mt")
    assert main(["import-bank", str(fixtures_without_assets(tmp_path / "items"))]) == 1
    assert capsys.readouterr().err.startswith("import-bank: ")


def test_bad_s3_uri() -> None:
    with pytest.raises(BankImportError, match="no bucket"):
        parse_s3_uri("s3:///prefix")
    assert parse_s3_uri("s3://bank-source/2026/a") == ("bank-source", "2026/a")
    assert parse_s3_uri("s3://bank-source") == ("bank-source", "")
    assert parse_s3_uri("/home/x/bank") is None
