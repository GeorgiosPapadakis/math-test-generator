"""The LaTeX worker is a separate program (ADR-0005): standard library only, never `mt`.

`mt` never imports the worker either; the app reaches it over HTTP (`mt.render`).
"""

import sys
from pathlib import Path

from tests.test_architecture import SRC, _imported_modules

WORKER_SRC = Path(__file__).resolve().parents[1] / "worker"


def outside_stdlib(src: Path, package: str) -> list[str]:
    bad: list[str] = []
    for path in sorted(src.joinpath(package).rglob("*.py")):
        for name in _imported_modules(path, src):
            top = name.split(".")[0]
            if top and top != package and top not in sys.stdlib_module_names:
                bad.append(f"{path.relative_to(src)} imports {name}")
    return bad


def test_worker_imports_only_the_standard_library() -> None:
    assert WORKER_SRC.joinpath("latex_worker", "__init__.py").is_file()
    assert outside_stdlib(WORKER_SRC, "latex_worker") == []


def test_mt_never_imports_the_worker() -> None:
    bad = [
        f"{path.relative_to(SRC)} imports {name}"
        for path in sorted(SRC.joinpath("mt").rglob("*.py"))
        for name in _imported_modules(path, SRC)
        if name.split(".")[0] == "latex_worker"
    ]
    assert bad == []


def test_control_third_party_import_is_caught(tmp_path: Path) -> None:
    pkg = tmp_path / "latex_worker"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("import json\nfrom . import x\n", encoding="utf-8")
    (pkg / "bad.py").write_text("import httpx\nfrom mt.domain import Item\n", encoding="utf-8")
    assert outside_stdlib(tmp_path, "latex_worker") == [
        "latex_worker/bad.py imports httpx",
        "latex_worker/bad.py imports mt.domain",
        "latex_worker/bad.py imports mt.domain.Item",
    ]
