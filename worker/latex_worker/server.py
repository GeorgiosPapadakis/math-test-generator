"""HTTP front of the worker: `POST /compile` and `GET /healthz` (MT-I3 v1).

One compile runs at a time (a lock); other requests wait. Each job gets a fresh
directory under the jobs root on the tmpfs, removed afterwards.
"""

import base64
import json
import shutil
import sys
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from latex_worker.bundle import MAX_BUNDLE_BYTES, BundleError, extract_bundle
from latex_worker.compiler import Limits, Outcome, run_xelatex

# A body this large is drained and refused; a larger one is refused without reading.
_DRAIN_LIMIT = 4 * MAX_BUNDLE_BYTES

_STATUS_CODES = {
    "ok": HTTPStatus.OK,
    "compile_error": HTTPStatus.UNPROCESSABLE_ENTITY,
    "timeout": HTTPStatus.UNPROCESSABLE_ENTITY,
    "limit_exceeded": HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    "bad_request": HTTPStatus.BAD_REQUEST,
}


class Worker:
    """Runs one job at a time in a fresh directory under `jobs_root`."""

    def __init__(self, jobs_root: Path, limits: Limits) -> None:
        self.jobs_root = jobs_root
        self.limits = limits
        self._lock = threading.Lock()

    def compile_bundle(self, data: bytes) -> Outcome:
        with self._lock:
            self.jobs_root.mkdir(parents=True, exist_ok=True)
            workdir = Path(tempfile.mkdtemp(prefix="job-", dir=self.jobs_root))
            try:
                extract_bundle(data, workdir)
                return run_xelatex(workdir, self.limits)
            finally:
                shutil.rmtree(workdir, ignore_errors=True)


def error_body(kind: str, detail: str, log: str = "", console: str = "") -> dict[str, Any]:
    return {"status": "error", "error": kind, "detail": detail, "log": log, "console": console}


def outcome_body(outcome: Outcome) -> dict[str, Any]:
    if outcome.status == "ok" and outcome.pdf is not None:
        return {
            "status": "ok",
            "pdf": base64.b64encode(outcome.pdf).decode("ascii"),
            "log": outcome.log,
            "console": outcome.console,
        }
    return error_body(outcome.status, outcome.detail, outcome.log, outcome.console)


def make_handler(worker: Worker) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "mt-latex-worker"
        sys_version = ""

        def _send_json(self, status: int, body: dict[str, Any]) -> None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _send_error_json(self, kind: str, detail: str) -> None:
            self._send_json(_STATUS_CODES[kind], error_body(kind, detail))

        def do_GET(self) -> None:
            if self.path == "/healthz":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"status": "error", "error": "not_found"})

        def do_POST(self) -> None:
            if self.path != "/compile":
                self._send_json(HTTPStatus.NOT_FOUND, {"status": "error", "error": "not_found"})
                return
            raw_length = self.headers.get("Content-Length")
            if raw_length is None or not raw_length.isdigit():
                self.close_connection = True
                self._send_error_json("bad_request", "Content-Length is required")
                return
            length = int(raw_length)
            if length > MAX_BUNDLE_BYTES:
                self._refuse_large_body(length)
                return
            data = self.rfile.read(length)
            try:
                outcome = worker.compile_bundle(data)
            except BundleError as exc:
                self._send_error_json(exc.kind, exc.detail)
                return
            self._send_json(_STATUS_CODES[outcome.status], outcome_body(outcome))

        def _refuse_large_body(self, length: int) -> None:
            if length <= _DRAIN_LIMIT:
                remaining = length
                while remaining > 0:
                    chunk = self.rfile.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        break
                    remaining -= len(chunk)
            else:
                self.close_connection = True
            self._send_error_json("limit_exceeded", f"bundle is over {MAX_BUNDLE_BYTES} bytes")

        def log_message(self, format: str, *args: Any) -> None:
            sys.stderr.write(f"latex-worker: {self.address_string()} {format % args}\n")

    return Handler


def serve(worker: Worker, host: str, port: int) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(worker))
    server.daemon_threads = True
    sys.stderr.write(f"latex-worker: listening on {host}:{port}\n")
    server.serve_forever()
