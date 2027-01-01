"""Run XeLaTeX on one job directory, with limits, and classify the result.

XeLaTeX runs once with `-no-shell-escape -halt-on-error`. The kpathsea settings
`openin_any=p`, `openout_any=p` and `shell_escape=f` come from texmf.cnf and are
repeated in the environment here. `prlimit` caps CPU seconds and the size of any
file written; the wall-time limit kills the whole process group.
"""

import os
import re
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

MAX_LOG_CHARS = 200_000
MAX_PDF_BYTES = 32 * 1024 * 1024
FSIZE_LIMIT_BYTES = 64 * 1024 * 1024

Status = Literal["ok", "compile_error", "timeout", "limit_exceeded"]

XELATEX = (
    "xelatex",
    "-no-shell-escape",
    "-halt-on-error",
    "-interaction=nonstopmode",
    "-file-line-error",
    "main.tex",
)
SANDBOX_ENV = {"openin_any": "p", "openout_any": "p", "shell_escape": "f"}

# A compile log with one of these lines means the sandbox setup is broken (a cache or
# format that wants to be written on the read-only root, a font lookup that fails).
_SETUP_PROBLEMS = re.compile(
    r"Permission denied|Read-only file system|[Ff]ontconfig (?:error|warning)"
    r"|mktex(?:fmt|tfm|pk|mf)|I can't write on file|not writable"
)


@dataclass(frozen=True)
class Outcome:
    status: Status
    detail: str
    log: str
    console: str
    pdf: bytes | None = None


@dataclass(frozen=True)
class Limits:
    timeout_s: float
    cpu_s: int
    fsize_bytes: int = FSIZE_LIMIT_BYTES


def setup_problems(*texts: str) -> list[str]:
    """Lines that show a broken sandbox setup (used by the start-up check)."""
    return [
        line.strip() for text in texts for line in text.splitlines() if _SETUP_PROBLEMS.search(line)
    ]


def command(limits: Limits) -> list[str]:
    return [
        "prlimit",
        f"--cpu={limits.cpu_s}",
        f"--fsize={limits.fsize_bytes}",
        "--",
        *XELATEX,
    ]


def _tail(text: str) -> str:
    return text if len(text) <= MAX_LOG_CHARS else "[…truncated…]\n" + text[-MAX_LOG_CHARS:]


def _read_log(workdir: Path) -> str:
    try:
        return (workdir / "main.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def run_xelatex(workdir: Path, limits: Limits) -> Outcome:
    """Compile `workdir/main.tex`. The caller owns and removes `workdir`."""
    proc = subprocess.Popen(
        command(limits),
        cwd=workdir,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, **SANDBOX_ENV},
        start_new_session=True,
    )
    try:
        raw, _ = proc.communicate(timeout=limits.timeout_s)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        raw, _ = proc.communicate()
        console = _tail(raw.decode("utf-8", errors="replace"))
        detail = f"compile took over {limits.timeout_s:g} s"
        return Outcome("timeout", detail, _tail(_read_log(workdir)), console)

    console = _tail(raw.decode("utf-8", errors="replace"))
    log = _tail(_read_log(workdir))
    code = proc.returncode
    if code in (-signal.SIGXCPU, -signal.SIGXFSZ, 128 + signal.SIGXCPU, 128 + signal.SIGXFSZ):
        return Outcome("limit_exceeded", "CPU time or file size limit reached", log, console)
    pdf_path = workdir / "main.pdf"
    if code != 0 or not pdf_path.is_file():
        return Outcome("compile_error", f"xelatex exit code {code}", log, console)
    if pdf_path.stat().st_size > MAX_PDF_BYTES:
        return Outcome("limit_exceeded", f"PDF is over {MAX_PDF_BYTES} bytes", log, console)
    return Outcome("ok", "", log, console, pdf_path.read_bytes())
