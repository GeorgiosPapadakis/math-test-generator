"""Run the docker CLI from integration tests (worker sandbox checks)."""

import json
import subprocess
from pathlib import Path
from typing import Any

COMPOSE_FILE = Path(__file__).resolve().parents[1] / "infra" / "compose" / "compose.yaml"
WORKER_IMAGE = "mt-latex-worker:local"


def docker(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=timeout, check=False
    )


def compose(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return docker("compose", "-f", str(COMPOSE_FILE), *args, timeout=timeout)


def container_id(service: str) -> str:
    result = compose("ps", "-q", service)
    cid = result.stdout.strip()
    assert result.returncode == 0 and cid, f"service {service} is not running: {result.stderr}"
    return cid


def inspect(kind: str, name: str) -> dict[str, Any]:
    result = docker(kind, "inspect", name)
    assert result.returncode == 0, result.stderr
    (data,) = json.loads(result.stdout)
    assert isinstance(data, dict)
    return data


# Tries a TCP connection to each host:port argument; prints {target: "ok" | "error: ..."}.
CONNECT_PROBE = """
import json, socket, sys
result = {}
for target in sys.argv[1:]:
    host, port = target.rsplit(":", 1)
    try:
        socket.create_connection((host, int(port)), timeout=3).close()
        result[target] = "ok"
    except OSError as exc:
        result[target] = f"error: {exc}"
print(json.dumps(result))
"""


def probe_in_worker(*targets: str) -> dict[str, str]:
    result = compose("exec", "-T", "latex-worker", "python3", "-c", CONNECT_PROBE, *targets)
    assert result.returncode == 0, result.stderr
    data: dict[str, str] = json.loads(result.stdout)
    return data


def probe_on_bridge(*targets: str) -> dict[str, str]:
    """The same probe in the worker image, on Docker's default bridge network."""
    result = docker(
        "run", "--rm", "--network", "bridge", "--entrypoint", "python3", WORKER_IMAGE,
        "-c", CONNECT_PROBE, *targets,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    data: dict[str, str] = json.loads(result.stdout)
    return data
