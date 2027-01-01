"""LaTeX worker: the only place XeLaTeX runs (ADR-0001, ADR-0005, architecture section 7).

A small HTTP service that implements the Renderer contract (MT-I3 v1):

    POST /compile   body: uncompressed tar with `main.tex` and asset files
                    200 {"status": "ok", "pdf": <base64>, "log": ..., "console": ...}
                    422 {"status": "error", "error": "compile_error" | "timeout", ...}
                    413 {"status": "error", "error": "limit_exceeded", ...}
                    400 {"status": "error", "error": "bad_request", ...}
    GET  /healthz   200 once the start-up compile has succeeded

Standard library only: this package runs in its own image and never imports `mt`.
"""
