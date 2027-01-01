"""`mt.render` client against a mocked worker (unit tests, no services)."""

import base64
import io
import tarfile
from typing import Any

import httpx
import pytest

from mt.render import HttpRenderer, RenderError, RenderSettings, fetch_assets, make_bundle

PDF = b"%PDF-1.7 fake"


def renderer_for(handler: Any) -> HttpRenderer:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return HttpRenderer(RenderSettings("http://worker.test/"), client)


def answer(status: int, body: Any) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    return handler


# --- bundle ---------------------------------------------------------------------------


def test_bundle_is_deterministic_tar_with_main_first() -> None:
    assets = {"items/b/z.png": b"z", "items/a/y.png": b"yy"}
    first = make_bundle("Γεια $x$", assets)
    assert first == make_bundle("Γεια $x$", dict(reversed(list(assets.items()))))
    with tarfile.open(fileobj=io.BytesIO(first), mode="r:") as tar:
        members = tar.getmembers()
        assert [m.name for m in members] == ["main.tex", "items/a/y.png", "items/b/z.png"]
        assert all(m.isreg() and m.mtime == 0 for m in members)
        main = tar.extractfile(members[0])
        assert main is not None
        assert main.read().decode("utf-8") == "Γεια $x$"


def test_bundle_refuses_an_asset_named_main_tex() -> None:
    with pytest.raises(ValueError):
        make_bundle("x", {"main.tex": b"y"})


def test_fetch_assets_reads_each_key() -> None:
    class Store:
        def get(self, key: str) -> bytes:
            return key.encode()

        def put(self, key: str, data: bytes, content_type: str | None = None) -> None: ...

        def exists(self, key: str) -> bool:
            return True

        def presign_get(self, key: str, expires_s: int = 3600) -> str:
            return ""

    assert fetch_assets(Store(), ["items/a/x.png"]) == {"items/a/x.png": b"items/a/x.png"}


# --- responses ------------------------------------------------------------------------


def test_ok_response_returns_pdf_and_log() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["type"] = request.headers["content-type"]
        seen["body"] = request.content
        body = {
            "status": "ok",
            "pdf": base64.b64encode(PDF).decode(),
            "log": "LOG",
            "console": "CON",
        }
        return httpx.Response(200, json=body)

    result = renderer_for(handler).compile("main", {"items/a/f.png": b"png"})
    assert result.pdf == PDF
    assert result.log == "LOG"
    assert result.console == "CON"
    assert seen["url"] == "http://worker.test/compile"
    assert seen["type"] == "application/x-tar"
    assert seen["body"] == make_bundle("main", {"items/a/f.png": b"png"})


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (422, "compile_error"),
        (422, "timeout"),
        (413, "limit_exceeded"),
        (400, "bad_request"),
    ],
)
def test_worker_errors_keep_kind_detail_and_log(status: int, kind: str) -> None:
    body = {"status": "error", "error": kind, "detail": "D", "log": "L"}
    with pytest.raises(RenderError) as exc:
        renderer_for(answer(status, body)).compile("x", {})
    assert (exc.value.kind, exc.value.detail, exc.value.log) == (kind, "D", "L")


def test_gateway_413_without_json_is_limit_exceeded() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(413, text="<html>413 Request Entity Too Large</html>")

    with pytest.raises(RenderError) as exc:
        renderer_for(handler).compile("x", {})
    assert exc.value.kind == "limit_exceeded"


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (502, "<html>bad gateway</html>"),
        (404, {"status": "error", "error": "not_found"}),
        (200, {"status": "ok", "pdf": "%%% not base64 %%%"}),
        (200, {"status": "ok"}),
        (200, ["not", "a", "dict"]),
    ],
)
def test_unexpected_responses_are_unavailable(status: int, body: Any) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    with pytest.raises(RenderError) as exc:
        renderer_for(handler).compile("x", {})
    assert exc.value.kind == "unavailable"


@pytest.mark.parametrize(
    "error", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow")], ids=["connect", "timeout"]
)
def test_transport_errors_are_unavailable(error: Exception) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    renderer = renderer_for(handler)
    with pytest.raises(RenderError) as exc:
        renderer.compile("x", {})
    assert exc.value.kind == "unavailable"
    renderer.close()


# --- settings -------------------------------------------------------------------------


def test_settings_defaults_and_env() -> None:
    assert RenderSettings.from_env({}) == RenderSettings("http://127.0.0.1:8090", 60.0)
    assert RenderSettings.from_env({"MT_WORKER_PORT": "9000"}).base_url == "http://127.0.0.1:9000"
    env = {"MT_WORKER_URL": "http://latex-worker:8080", "MT_WORKER_HTTP_TIMEOUT_S": "5"}
    assert RenderSettings.from_env(env) == RenderSettings("http://latex-worker:8080", 5.0)


def test_default_client_is_created() -> None:
    renderer = HttpRenderer(RenderSettings("http://127.0.0.1:1"))
    renderer.close()
