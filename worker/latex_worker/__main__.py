"""Start the worker: a warm-up compile first, then the HTTP server.

The warm-up compiles a small Greek-and-math document with the same fonts as the
exam templates. If it fails, or if its log shows a write or font-cache problem on
the read-only root, the process exits and the container never becomes healthy.

Environment: MT_WORKER_PORT (8080), MT_WORKER_TIMEOUT_S (30), MT_WORKER_JOBS_DIR
(/tmp/jobs).
"""

import io
import os
import sys
import tarfile
from pathlib import Path

from latex_worker.compiler import Limits, setup_problems
from latex_worker.server import Worker, serve

WARM_UP_TEX = r"""\documentclass{article}
\usepackage{fontspec}
\usepackage{polyglossia}
\setdefaultlanguage{greek}
\setotherlanguage{english}
\usepackage{unicode-math}
\setmainfont{LibertinusSerif}[Extension=.otf, UprightFont=*-Regular, BoldFont=*-Bold,
  ItalicFont=*-Italic, BoldItalicFont=*-BoldItalic]
\setmathfont{LibertinusMath-Regular.otf}
\begin{document}
Έλεγχος εκκίνησης: $\sqrt{x^2} = |x|$, $α \in ℝ$.
\end{document}
"""


def warm_up_bundle() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:") as tar:
        data = WARM_UP_TEX.encode("utf-8")
        info = tarfile.TarInfo("main.tex")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def warm_up(worker: Worker) -> list[str]:
    """Return the problems found; empty when the worker is ready."""
    outcome = worker.compile_bundle(warm_up_bundle())
    problems = setup_problems(outcome.log, outcome.console)
    if outcome.status != "ok":
        problems.insert(0, f"warm-up compile failed: {outcome.status} ({outcome.detail})")
        problems.append(outcome.console[-4000:])
    return problems


def main() -> int:
    timeout_s = float(os.environ.get("MT_WORKER_TIMEOUT_S", "30"))
    limits = Limits(timeout_s=timeout_s, cpu_s=int(timeout_s) + 5)
    worker = Worker(Path(os.environ.get("MT_WORKER_JOBS_DIR", "/tmp/jobs")), limits)
    problems = warm_up(worker)
    if problems:
        sys.stderr.write("latex-worker: not ready\n" + "\n".join(problems) + "\n")
        return 1
    sys.stderr.write("latex-worker: warm-up compile OK\n")
    serve(worker, "0.0.0.0", int(os.environ.get("MT_WORKER_PORT", "8080")))
    return 0  # pragma: no cover  (serve_forever does not return)


if __name__ == "__main__":
    sys.exit(main())
