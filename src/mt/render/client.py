"""HTTP client for the LaTeX worker (Renderer contract MT-I3 v1, architecture section 4.3).

Request: `POST /compile` with an uncompressed tar holding `main.tex` and the asset
files at their object keys (`items/<item_id>/<file>`, MT-D28). Response: JSON with
the base64 PDF and the compile log, or a structured error.

Settings from the environment:

    MT_WORKER_URL        default http://127.0.0.1:<MT_WORKER_PORT or 8090>
    MT_WORKER_HTTP_TIMEOUT_S   default 60
"""

import base64
import io
import os
import tarfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx

from mt.storage import ObjectStore

ErrorKind = Literal["timeout", "compile_error", "limit_exceeded", "bad_request", "unavailable"]
_WORKER_ERRORS: frozenset[str] = frozenset(
    {"timeout", "compile_error", "limit_exceeded", "bad_request"}
)
MAIN_FILE = "main.tex"


@dataclass(frozen=True)
class RenderResult:
    pdf: bytes
    log: str  # main.log
    console: str = ""  # XeLaTeX terminal output (also shows fontconfig messages)


class RenderError(Exception):
    """The worker refused or failed the job. `unavailable` is a client-side kind."""

    def __init__(self, kind: ErrorKind, detail: str, log: str = "") -> None:
        self.kind: ErrorKind = kind
        self.detail = detail
        self.log = log
        super().__init__(f"{kind}: {detail}")


class Renderer(Protocol):
    def compile(self, main_tex: str, assets: Mapping[str, bytes]) -> RenderResult: ...


@dataclass(frozen=True)
class RenderSettings:
    base_url: str
    timeout_s: float = 60.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "RenderSettings":
        port = env.get("MT_WORKER_PORT", "8090")
        return cls(
            base_url=env.get("MT_WORKER_URL", f"http://127.0.0.1:{port}"),
            timeout_s=float(env.get("MT_WORKER_HTTP_TIMEOUT_S", "60")),
        )


def make_bundle(main_tex: str, assets: Mapping[str, bytes]) -> bytes:
    """A deterministic uncompressed tar: `main.tex` first, then assets sorted by key."""
    if MAIN_FILE in assets:
        raise ValueError(f"an asset cannot be named {MAIN_FILE}")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:", format=tarfile.PAX_FORMAT) as tar:
        files = [(MAIN_FILE, main_tex.encode("utf-8")), *sorted(assets.items())]
        for name, data in files:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            info.mtime = 0
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def fetch_assets(store: ObjectStore, keys: Iterable[str]) -> dict[str, bytes]:
    """Read the asset objects for one bundle (the `assets` bucket store)."""
    return {key: store.get(key) for key in keys}


class HttpRenderer:
    """`Renderer` over HTTP. Pass `client` to reuse a connection pool or for tests."""

    def __init__(self, settings: RenderSettings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self._client = client or httpx.Client(timeout=settings.timeout_s)

    def compile(self, main_tex: str, assets: Mapping[str, bytes]) -> RenderResult:
        bundle = make_bundle(main_tex, assets)
        url = self.settings.base_url.rstrip("/") + "/compile"
        try:
            response = self._client.post(
                url, content=bundle, headers={"Content-Type": "application/x-tar"}
            )
        except httpx.TimeoutException as exc:
            raise RenderError("unavailable", f"no answer from the worker: {exc}") from exc
        except httpx.HTTPError as exc:
            raise RenderError("unavailable", f"cannot reach the worker: {exc}") from exc
        return _parse(response)

    def close(self) -> None:
        self._client.close()


def _parse(response: httpx.Response) -> RenderResult:
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        if response.status_code == 413:  # the gateway's own size limit (HTML body)
            raise RenderError("limit_exceeded", "bundle too large")
        raise RenderError("unavailable", f"unexpected worker response: HTTP {response.status_code}")
    log = str(body.get("log", ""))
    if response.status_code == 200 and body.get("status") == "ok":
        try:
            pdf = base64.b64decode(str(body["pdf"]), validate=True)
        except (KeyError, ValueError) as exc:
            raise RenderError("unavailable", "worker sent an invalid PDF field", log) from exc
        return RenderResult(pdf=pdf, log=log, console=str(body.get("console", "")))
    kind = body.get("error")
    detail = str(body.get("detail", ""))
    if kind in _WORKER_ERRORS:
        raise RenderError(kind, detail, log)
    raise RenderError(
        "unavailable", f"unexpected worker response: HTTP {response.status_code} {kind}", log
    )
