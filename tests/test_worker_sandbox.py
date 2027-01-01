"""The LaTeX worker's container sandbox (architecture section 7, MT-M3 Verify line).

No internet: the worker is attached only to internal networks and publishes no port;
from inside it, DNS and TCP to the internet, to postgres and to seaweedfs all fail.
Controls: the same probe reaches the gateway on the internal network, and reaches the
internet from the same image on Docker's default bridge network.

The dev/CI gateway (decision E1) proxies only POST /compile and GET /healthz.
"""

import uuid
from typing import Any

import httpx
import pytest
from latex_worker.compiler import setup_problems

from mt.builder.build import fill, load_template
from mt.render import HttpRenderer, RenderSettings
from tests.docker_helpers import (
    WORKER_IMAGE,
    compose,
    container_id,
    docker,
    inspect,
    probe_in_worker,
    probe_on_bridge,
)

pytestmark = pytest.mark.integration

INTERNET = ("example.com:443", "1.1.1.1:443", "8.8.8.8:53")
OTHER_SERVICES = ("postgres:5432", "seaweedfs:8333")


@pytest.fixture(scope="module")
def worker() -> dict[str, Any]:
    return inspect("container", container_id("latex-worker"))


# --- no internet --------------------------------------------------------------------------


def test_worker_networks_are_all_internal(worker: dict[str, Any]) -> None:
    networks = worker["NetworkSettings"]["Networks"]
    assert len(networks) >= 1
    for name in networks:
        assert inspect("network", name)["Internal"] is True, name


def test_worker_publishes_no_port(worker: dict[str, Any]) -> None:
    assert not worker["HostConfig"]["PortBindings"]
    assert all(not bindings for bindings in (worker["NetworkSettings"]["Ports"] or {}).values())


def test_worker_has_no_internet_and_no_other_services() -> None:
    result = probe_in_worker(*INTERNET, *OTHER_SERVICES)
    assert set(result) == {*INTERNET, *OTHER_SERVICES}
    for target, outcome in result.items():
        assert outcome.startswith("error"), f"{target}: {outcome}"


def test_control_probe_reaches_the_gateway_on_the_internal_network() -> None:
    assert probe_in_worker("latex-gateway:8090") == {"latex-gateway:8090": "ok"}


def test_control_same_image_reaches_the_internet_on_the_bridge_network() -> None:
    # Shows that the failures above come from the network, not from the image or probe.
    result = probe_on_bridge("1.1.1.1:443", "example.com:443")
    assert result == {"1.1.1.1:443": "ok", "example.com:443": "ok"}


# --- container limits ---------------------------------------------------------------------


def test_worker_container_settings(worker: dict[str, Any]) -> None:
    host = worker["HostConfig"]
    assert host["ReadonlyRootfs"] is True
    assert worker["Config"]["User"] == "10001:10001"
    assert host["CapDrop"] == ["ALL"]
    assert "no-new-privileges:true" in host["SecurityOpt"]
    assert host["PidsLimit"] == 64
    assert host["Memory"] == 1024**3
    assert host["NanoCpus"] == 1_000_000_000
    assert "/tmp" in host["Tmpfs"]
    assert host["Init"] is True


def test_worker_runs_as_non_root_on_a_read_only_root() -> None:
    script = (
        "import os\n"
        "print(os.getuid())\n"
        "for path in ('/probe', '/app/probe', '/opt/texlive/probe'):\n"
        "    try:\n"
        "        open(path, 'w')\n"
        "        print('WRITABLE', path)\n"
        "    except OSError as exc:\n"
        "        print('refused', path, exc.errno)\n"
        "open('/tmp/probe', 'w').close()\n"
        "print('tmp ok')\n"
    )
    result = compose("exec", "-T", "latex-worker", "python3", "-c", script)
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[0] == "10001"
    assert "WRITABLE" not in result.stdout
    assert lines[-1] == "tmp ok"  # control: the tmpfs work area is writable


def test_normal_compile_shows_no_write_or_font_cache_problem(renderer: HttpRenderer) -> None:
    result = renderer.compile(fill(load_template("exam.tex"), "Ελληνικά $x^2$"), {})
    assert setup_problems(result.log, result.console) == []
    # Control: the detector does see such lines.
    assert setup_problems("Fontconfig error: No writable cache directories") != []


def test_control_passwd_probe_detects_a_leak_without_paranoid_mode() -> None:
    # Same \openin probe as test_worker_security, but with openin_any=a (not paranoid):
    # the leak is visible, so the security test can fail.
    tex = (
        r"\newread\r\immediate\openin\r=/etc/passwd \read\r to\x "
        r"\immediate\write16{LEAK:\x}\end"
    )
    result = docker(
        "run", "--rm", "--read-only", "--tmpfs", "/tmp", "--network", "none",
        "-e", "openin_any=a", "-w", "/tmp", "--entrypoint", "xetex", WORKER_IMAGE,
        "-no-shell-escape", "-interaction=nonstopmode", tex,
    )  # fmt: skip
    assert "LEAK:root:x:0:0" in result.stdout


# --- the gateway (dev/CI only) ------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/"),
        ("GET", "/compile"),
        ("PUT", "/compile"),
        ("POST", "/healthz"),
        ("GET", "/healthz/x"),
        ("POST", "/compile/x"),
        ("GET", "/anything"),
        ("GET", "/../etc/passwd"),
    ],
)
def test_gateway_forwards_only_compile_and_healthz(
    render_settings: RenderSettings, method: str, path: str
) -> None:
    marker = uuid.uuid4().hex
    url = f"{render_settings.base_url}{path}?probe={marker}"
    response = httpx.request(method, url, content=b"x" if method != "GET" else None)
    assert response.status_code in {400, 404, 405}, response.text
    # Nothing reached the worker: its access log never shows the marker.
    assert marker not in compose("logs", "latex-worker").stdout


def test_control_forwarded_request_shows_in_the_worker_log(
    render_settings: RenderSettings,
) -> None:
    # /healthz is forwarded with its query string; the worker logs it (and answers 404,
    # since only the bare path is its health check). So the log check above can fail.
    assert httpx.get(f"{render_settings.base_url}/healthz").json() == {"status": "ok"}
    marker = uuid.uuid4().hex
    response = httpx.get(f"{render_settings.base_url}/healthz?probe={marker}")
    assert response.json() == {"status": "error", "error": "not_found"}
    assert marker in compose("logs", "latex-worker").stdout
