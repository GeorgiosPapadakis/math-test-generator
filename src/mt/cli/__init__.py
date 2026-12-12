"""Command-line entry point: `mt <command>`."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

from sqlalchemy.exc import ProgrammingError, SQLAlchemyError
from sqlalchemy.orm import Session

from mt.bank.db import make_engine
from mt.bank.folders import ItemFolderError
from mt.bank.importer import BankImportError, import_items, load_source
from mt.cli.licenses import find_license_violations
from mt.storage import (
    S3ObjectStore,
    S3Settings,
    StorageError,
    ensure_buckets,
    s3_client,
    wait_ready,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mt", description="Math Test Generator tools.")
    commands = parser.add_subparsers(dest="command", required=True)

    licenses = commands.add_parser(
        "check-licenses",
        help="fail if a committed item has a license outside the allowed list (MT-D6)",
    )
    licenses.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path("fixtures")],
        help="files or folders to scan (default: fixtures)",
    )

    bank = commands.add_parser(
        "import-bank",
        help="load item folders into the database as published items (D9)",
    )
    bank.add_argument("source", help="folder of item folders, or s3://<bucket>/<prefix>")
    bank.add_argument(
        "--subject",
        default=os.environ.get("MT_IMPORT_SUBJECT", "giorgos"),
        help="who is recorded on the status events (default: $MT_IMPORT_SUBJECT or giorgos)",
    )

    args = parser.parse_args(argv)
    if args.command == "check-licenses":
        return _check_licenses(args.paths)
    if args.command == "import-bank":
        return _import_bank(args.source, args.subject)
    parser.error(f"unknown command {args.command}")  # pragma: no cover  (argparse rejects it first)


def _check_licenses(paths: list[Path]) -> int:
    checked, violations = find_license_violations(paths)
    for v in violations:
        print(f"LICENSE ERROR {v}", file=sys.stderr)
    if violations:
        print(f"check-licenses: {len(violations)} problem(s) in {checked} item(s)", file=sys.stderr)
        return 1
    print(f"check-licenses: {checked} item(s) OK")
    return 0


def _import_bank(source: str, subject: str) -> int:
    client = s3_client(S3Settings.from_env())
    engine = make_engine()
    try:
        wait_ready(client)
        ensure_buckets(client)
        with tempfile.TemporaryDirectory() as tmp:
            loaded = load_source(source, client, Path(tmp))
            with Session(engine) as session:
                summary = import_items(loaded, session, S3ObjectStore(client, "assets"), subject)
    except ItemFolderError as exc:
        for problem in exc.problems:
            print(f"IMPORT ERROR {problem}", file=sys.stderr)
        print(f"import-bank: {len(exc.problems)} problem(s); nothing imported", file=sys.stderr)
        return 1
    except ProgrammingError as exc:
        print(f"import-bank: {exc}\n(did you run `uv run alembic upgrade head`?)", file=sys.stderr)
        return 1
    except (BankImportError, StorageError, SQLAlchemyError) as exc:
        print(f"import-bank: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(summary.line())
    return 0
