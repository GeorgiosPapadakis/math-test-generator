"""Module dependency check (MT-D22, ADR-0005).

The pure core (`domain`, `selector`, `builder`) imports no I/O module: no `mt`
I/O adapter and no I/O library. The check reads the source with `ast`, so it
covers `import x`, `from x import y` and relative imports.

Known limit: dynamic imports (`importlib.import_module("mt.storage")`,
`__import__(...)`) are not detected. Code review covers them.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
PURE_PACKAGES = ("mt.domain", "mt.selector", "mt.builder")

IO_MODULES = (
    # mt I/O adapters (architecture section 3)
    "mt.bank",
    "mt.archive",
    "mt.render",
    "mt.storage",
    "mt.auth",
    "mt.parser",
    "mt.llm",
    "mt.cli",
    "mt.web",
    # I/O libraries
    "sqlalchemy",
    "alembic",
    "psycopg",
    "psycopg2",
    "asyncpg",
    "boto3",
    "botocore",
    "aiobotocore",
    "httpx",
    "requests",
    "urllib3",
    "aiohttp",
    "fastapi",
    "starlette",
    "uvicorn",
    "socket",
    "subprocess",
    "urllib.request",
    "http.client",
)


def _is_io(module: str) -> bool:
    return any(module == m or module.startswith(m + ".") for m in IO_MODULES)


def _module_name(path: Path, src: Path) -> str:
    parts = list(path.relative_to(src).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imported_modules(path: Path, src: Path) -> list[str]:
    """Absolute names of every module that `path` imports."""
    module = _module_name(path, src)
    is_package = path.name == "__init__.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                package = module.split(".") if is_package else module.split(".")[:-1]
                base_parts = package[: len(package) - (node.level - 1)]
                base = ".".join([*base_parts, node.module] if node.module else base_parts)
            else:
                base = node.module or ""
            names.append(base)
            # `from mt import storage` imports the module mt.storage
            names.extend(f"{base}.{alias.name}" for alias in node.names)
    return names


def forbidden_imports(src: Path, packages: tuple[str, ...]) -> list[str]:
    violations: list[str] = []
    for package in packages:
        package_dir = src.joinpath(*package.split("."))
        for path in sorted(package_dir.rglob("*.py")):
            for name in _imported_modules(path, src):
                if _is_io(name):
                    violations.append(f"{path.relative_to(src)} imports {name}")
    return violations


def test_pure_core_imports_no_io_module() -> None:
    for package in PURE_PACKAGES:
        assert SRC.joinpath(*package.split(".")).is_dir(), f"{package} not found"
    assert forbidden_imports(SRC, PURE_PACKAGES) == []


@pytest.mark.parametrize(
    "source",
    [
        "import mt.storage\n",
        "from mt.storage import ObjectStore\n",
        "from mt import bank\n",
        "from ..render import client\n",
        "from .. import llm\n",
        "import sqlalchemy.orm\n",
        "def f():\n    import httpx\n",
    ],
)
def test_selector_cannot_import_io_module(tmp_path: Path, source: str) -> None:
    selector = tmp_path / "mt" / "selector"
    selector.mkdir(parents=True)
    (tmp_path / "mt" / "__init__.py").write_text("", encoding="utf-8")
    (selector / "__init__.py").write_text("", encoding="utf-8")
    (selector / "bad.py").write_text(source, encoding="utf-8")

    violations = forbidden_imports(tmp_path, ("mt.selector",))

    assert len(violations) >= 1
    assert all(v.startswith("mt/selector/bad.py imports ") for v in violations)


def test_control_pure_imports_are_allowed(tmp_path: Path) -> None:
    selector = tmp_path / "mt" / "selector"
    selector.mkdir(parents=True)
    (selector / "__init__.py").write_text(
        "import random\nfrom mt.domain import Item\nfrom ..domain import Constraints\n"
        "from . import rules\nimport mt.bankruptcy_rules\n",
        encoding="utf-8",
    )
    assert forbidden_imports(tmp_path, ("mt.selector",)) == []
