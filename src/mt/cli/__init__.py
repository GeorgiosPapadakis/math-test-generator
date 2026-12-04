"""Command-line entry point: `mt <command>`."""

import argparse
import sys
from pathlib import Path

from mt.cli.licenses import find_license_violations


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

    args = parser.parse_args(argv)
    if args.command == "check-licenses":
        return _check_licenses(args.paths)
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
