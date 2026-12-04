"""`mt check-licenses`: every committed item must carry an allowed license (MT-D6).

Scans the given paths recursively for `item.yaml` files and reads only their
`license` field. Full item validation is done by the folder loader and its tests.
"""

from pathlib import Path

import yaml

from mt.domain.licenses import FIXTURE_LICENSES, is_fixture_license

ITEM_FILE = "item.yaml"


def find_license_violations(paths: list[Path]) -> tuple[int, list[str]]:
    """Return (number of item files checked, list of violations)."""
    checked = 0
    violations: list[str] = []
    for root in paths:
        if not root.exists():
            violations.append(f"{root}: path not found")
            continue
        files = [root] if root.is_file() else sorted(root.rglob(ITEM_FILE))
        for path in files:
            checked += 1
            problem = _license_problem(path)
            if problem is not None:
                violations.append(f"{path.parent}: {problem}")
    return checked, violations


def _license_problem(path: Path) -> str | None:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        return f"cannot parse {path.name}: {exc}"
    if not isinstance(data, dict) or "license" not in data:
        return "no 'license' field"
    license_id = data["license"]
    if not isinstance(license_id, str) or not is_fixture_license(license_id):
        allowed = ", ".join(sorted(FIXTURE_LICENSES))
        return f"license {license_id!r} is not allowed (allowed: {allowed})"
    return None
