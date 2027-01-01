"""Untrusted LaTeX cannot run commands or read system files (MT-M3 Verify line, MT-R1).

Every document goes through the real worker. A leak would show up in the PDF text, the
log or the terminal output, so all three are checked. Controls show that the probes
can see success where the sandbox allows it (writing a file in the job directory).
"""

import httpx
import pytest

from mt.render import HttpRenderer, RenderError, RenderResult, RenderSettings
from tests.pdf_helpers import pdf_text

pytestmark = pytest.mark.integration

PASSWD_MARK = "root:x:0:0"
PREAMBLE = r"""\documentclass{article}
\usepackage{fontspec}
\setmainfont{LibertinusSerif}[Extension=.otf, UprightFont=*-Regular]
\begin{document}
"""


def doc(body: str) -> str:
    return f"{PREAMBLE}{body}\n\\end{{document}}\n"


def run(renderer: HttpRenderer, body: str) -> RenderResult | RenderError:
    try:
        return renderer.compile(doc(body), {})
    except RenderError as exc:
        return exc


def everything(outcome: RenderResult | RenderError) -> str:
    if isinstance(outcome, RenderError):
        return outcome.log + outcome.detail
    return pdf_text(outcome.pdf) + outcome.log + outcome.console


# --- \write18 -----------------------------------------------------------------------------

SHELL_PROBE = r"""\immediate\write18{echo PWNED > shell.txt}
\IfFileExists{shell.txt}{SHELL-RAN}{SHELL-BLOCKED}"""


def test_write18_does_not_run(renderer: HttpRenderer) -> None:
    result = renderer.compile(doc(SHELL_PROBE), {})
    text = pdf_text(result.pdf)
    assert "SHELL-BLOCKED" in text
    assert "SHELL-RAN" not in text
    assert "runsystem(echo PWNED > shell.txt)...disabled" in result.log


def test_control_file_written_by_tex_is_seen(renderer: HttpRenderer) -> None:
    # The \IfFileExists probe works: a file TeX itself writes in the job dir is found.
    body = r"""\newwrite\f\immediate\openout\f=probe.txt\immediate\write\f{x}\immediate\closeout\f
\IfFileExists{probe.txt}{FILE-SEEN}{FILE-MISSING}"""
    assert "FILE-SEEN" in pdf_text(renderer.compile(doc(body), {}).pdf)


@pytest.mark.parametrize("command", ["echo PIPE-RAN", "cat /etc/passwd"])
def test_piped_input_does_not_run(renderer: HttpRenderer, command: str) -> None:
    # With shell escape on, `echo` would typeset PIPE-RAN; here the pipe is not opened,
    # TeX looks for a file of that name and fails.
    outcome = run(renderer, f'\\input|"{command}" ')
    assert isinstance(outcome, RenderError)
    assert outcome.kind == "compile_error"
    assert f"I can't find file `\"|{command}\"'" in outcome.log
    assert "PIPE-RAN" not in outcome.log.replace(command, "")
    assert PASSWD_MARK not in everything(outcome)


# --- reading /etc/passwd ------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        r"\input{/etc/passwd}",
        r"\makeatletter\@@input /etc/passwd \makeatother",
        r"\newread\r\immediate\openin\r=/etc/passwd "
        r"\ifeof\r READ-REFUSED\else\read\r to\x \typeout{\x}READ:\x\fi",
        r"\input{../../../../etc/passwd}",
    ],
    ids=["latex-input", "primitive-input", "openin-read", "relative-parent"],
)
def test_etc_passwd_cannot_be_read(renderer: HttpRenderer, body: str) -> None:
    outcome = run(renderer, body)
    assert PASSWD_MARK not in everything(outcome)
    if isinstance(outcome, RenderResult):
        assert "READ-REFUSED" in pdf_text(outcome.pdf)


def test_absolute_path_cannot_be_written(renderer: HttpRenderer) -> None:
    body = r"\newwrite\g\immediate\openout\g=/tmp/outside.txt\immediate\write\g{x}"
    outcome = run(renderer, body)
    assert isinstance(outcome, RenderError)
    assert outcome.kind == "compile_error"
    assert "/tmp/outside.txt" in outcome.log


# --- errors and limits --------------------------------------------------------------------


def test_compile_error_returns_the_log(renderer: HttpRenderer) -> None:
    with pytest.raises(RenderError) as exc:
        renderer.compile(doc(r"\undefinedmacro"), {})
    assert exc.value.kind == "compile_error"
    assert "Undefined control sequence" in exc.value.log


def test_endless_loop_times_out_and_worker_recovers(renderer: HttpRenderer) -> None:
    with pytest.raises(RenderError) as exc:
        renderer.compile(doc(r"\def\x{\x}\x"), {})
    assert exc.value.kind == "timeout"
    # The process group was killed: the next job compiles normally.
    assert "OK-AFTER" in pdf_text(renderer.compile(doc("OK-AFTER"), {}).pdf)


def test_oversized_bundle_is_limit_exceeded(renderer: HttpRenderer) -> None:
    with pytest.raises(RenderError) as exc:
        renderer.compile(doc("x"), {"big.png": b"\0" * (20 * 1024 * 1024)})
    assert exc.value.kind == "limit_exceeded"
    assert "20971520" in exc.value.detail  # the worker's JSON answer, not the gateway's


def test_bundle_over_the_gateway_limit_is_limit_exceeded(renderer: HttpRenderer) -> None:
    with pytest.raises(RenderError) as exc:
        renderer.compile(doc("x"), {"big.png": b"\0" * (22 * 1024 * 1024)})
    assert exc.value.kind == "limit_exceeded"


def test_unsafe_bundle_path_is_bad_request(renderer: HttpRenderer) -> None:
    with pytest.raises(RenderError) as exc:
        renderer.compile(doc("x"), {"../evil.png": b"x"})
    assert exc.value.kind == "bad_request"


def test_not_a_tar_is_bad_request(render_settings: RenderSettings, renderer: HttpRenderer) -> None:
    response = httpx.post(f"{render_settings.base_url}/compile", content=b"not a tar" * 100)
    assert response.status_code == 400
    assert response.json()["error"] == "bad_request"
