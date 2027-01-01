# MT-M3 report — LaTeX worker and builder

## 1. Milestone ID

`MT-M3 — LaTeX worker and builder` (TB-1). Base: `main` at `105594c`.
Branch: `feat/mt-m3-latex-worker-builder`. First worker cycle with Claude Code (PLAN 0.1b, MT-D33): the worker edited and ran checks in the repo on Giorgos's machine; Giorgos ran the Verify-line commands in his own terminal. The work was done in two sessions. The first one built plan steps 1-12 and stopped before step 13. The second one ran steps 13, 10 (again), 14 and 15. Time spent: not timed.

## 2. What was done

- **Worker image** (`worker/Dockerfile`, multi-stage). Build stage: `debian:trixie-slim` with perl, wget, gnupg, xz; `install-tl` with `scheme-minimal`, no docs and no sources, into `/opt/texlive`, from the frozen TeX Live 2025 repo `ARG TL_REPO` (Utah historic `tlnet-final`). If that repo cannot be reached, the build falls back to `ARG TL_REPO_FALLBACK` (Chemnitz historic `tlnet-final`, Dockerfile line 12) and prints `TeX Live repository used: <repo>`. Then `tlmgr install $(cat tl-packages.txt)`, `mktexlsr`, `fmtutil-sys --byfmt xelatex`, and the doc and source trees are removed. The runtime stage has `debian:trixie-slim` with `python3` and `fontconfig`, the TeX tree, the fontconfig file `09-texlive.conf` and a system font cache built with `fc-cache -s`. The build also checks that Libertinus Serif is found. It has no perl and no compilers. It runs as user `10001:10001`. `HOME`, `XDG_CACHE_HOME`, `TEXMFHOME`, `TEXMFVAR` and `TEXMFCONFIG` point to `/tmp`. `openin_any=p`, `openout_any=p` and `shell_escape=f` are set both in `texmf.cnf` and in the environment.
- **Package list** (`worker/tl-packages.txt`): exactly the 17 packages of the plan. No dependency had to be added.
- **Worker service** (`worker/latex_worker/`, stdlib only; it never imports `mt`, and `mt` never imports it).
  - `bundle.py` checks an uncompressed tar before anything is written. It allows regular files only, and every path segment must match `[A-Za-z0-9_-][A-Za-z0-9._-]*`. It rejects duplicates, a file that is also used as a directory, and a bundle without `main.tex` at the root. Limits: 200 members and 20 MiB.
  - `compiler.py` runs `prlimit --cpu --fsize -- xelatex -no-shell-escape -halt-on-error -interaction=nonstopmode -file-line-error` in a new session. At the wall-time limit it kills the whole process group. It sorts the result into `ok`, `compile_error`, `timeout` or `limit_exceeded`.
  - `server.py` is a `ThreadingHTTPServer` that compiles one job at a time. Each job gets a fresh `mkdtemp` under `/tmp/jobs`, which is always removed.
  - `__main__.py` runs a warm-up compile (Greek text, math, Libertinus) before it serves. If the compile fails, or its log has a write, font-cache or `mktex…` line, the process exits, so `/healthz` never answers.
- **Compose** (`infra/compose/compose.yaml`).
  - Network `latex` with `internal: true`.
  - `latex-worker` is on `latex` only and publishes no port. It runs with `read_only`, a 256 MB tmpfs on `/tmp`, `user 10001:10001`, `cap_drop: [ALL]`, `no-new-privileges`, `pids_limit 64`, `cpus 1`, `mem_limit 1g`, `init`, and `MT_WORKER_TIMEOUT_S=15`. Its healthcheck uses Python `urllib`.
  - `latex-gateway` (`nginx:1.27-alpine`, dev and CI only, E1) has its config inline through `configs:` and publishes only `127.0.0.1:${MT_WORKER_PORT:-8090}`. It has two exact-match locations, `= /compile` (POST) and `= /healthz` (GET), and `location /` returns 404. `client_max_body_size` is 21m.
- **`mt.render`** (`src/mt/render/client.py`).
  - The `Renderer` protocol has `compile(main_tex, assets) -> RenderResult(pdf, log, console)`.
  - `HttpRenderer` uses httpx. `RenderSettings.from_env` reads `MT_WORKER_URL` (default `http://127.0.0.1:8090`) and `MT_WORKER_HTTP_TIMEOUT_S`.
  - `RenderError(kind, detail, log)` has the kinds `compile_error`, `timeout`, `limit_exceeded` and `bad_request`, plus `unavailable` on the client side. The gateway's own HTML 413 also maps to `limit_exceeded`.
  - `make_bundle` writes a deterministic tar: `main.tex` first, then the assets sorted by key, with mtime 0 and mode 644.
  - `fetch_assets(store, keys)`.
- **`mt.builder`** (pure; `test_architecture` stays green).
  - `build(selection, items, meta, layout=TB1_LAYOUT) -> BuiltExam(exam_tex, key_tex, assets)`.
  - `ExamMeta` has `title`, `course`, `chapters`, `school` and `date`. Every field is escaped with `escape_text`, which escapes `\ { } $ & # % _ ^ ~`, turns line breaks and tabs into spaces, and drops control characters.
  - `layout.py`: Α1 `A-proof` 10 μ., Α2 `A-objective` Σωστό-Λάθος α-ε 15 μ., Β, Γ and Δ 25 μ. each, total 100. There is no ορισμός variant (E3).
  - Item bodies and answers go in unchanged, each in an `mtitem` environment that sets `\graphicspath{{items/<id>/}}`.
  - The key shows `answer_latex`, or «Δεν υπάρχει επαληθευμένη λύση.» when it is missing (D11).
  - `BuildError` is raised for an unknown item id, for slots that do not match the layout, for a wrong item count in a slot, and for a template marker that does not appear exactly once.
  - The templates `exam.tex` and `key.tex` are package data, read with `importlib.resources`. Each has one `% MT:CONTENT` line.
- **Figure fixture** (D10): `fixtures/items/ch2-theme2-fig-01/` (`exercise`, `theme_2`, section `"2.3"`, `license: own`, `[FIXTURE]` body with `\includegraphics`). The asset key is `items/<id>/number-line.png` (MT-D28). The PNG is original, drawn by a stdlib-only script that was not kept; license own.
- **Tests**:
  - Unit tests: worker bundle, worker imports (with a control), render client (`httpx.MockTransport`), builder (including a Hypothesis escaping property), and fixtures (count 29, PNG signature and key).
  - Integration tests: golden, worker security, worker sandbox and build-render. They use the docker CLI and the new session fixture `renderer`, which waits for `/healthz`.
  - The CLI tests in `test_import_bank.py` import a copy of the fixtures without the figure item, so they never write to the real `assets` bucket.
- **CI**: `docker/setup-buildx-action@v3` and `docker/build-push-action@v6` build the image with `load: true`, tag `mt-latex-worker:local` and the GHA cache (`scope=latex-worker`), before `Start services`. `timeout-minutes` goes from 15 to 30.
- **README**: the worker and the gateway, `MT_WORKER_URL`, `MT_WORKER_PORT`, and using `--build` after a change under `worker/`.
- **CLAUDE.md**: mode changed from 100755 to 100644.

Tests: 195 before, 313 after. Coverage 99.56% (917 statements, 4 missed; the missed lines are from MT-M2).

### Appendix: approved worker plan

| # | Step | Status |
|---|---|---|
| 1 | Branch, `chmod -x CLAUDE.md` | Done |
| 2 | Dependencies (httpx, pypdf, pytest `pythonpath`, mypy `worker`, marker text) | Done |
| 3 | Worker image | Changed: font cache built in the runtime stage, `fontconfig` package, no `FONTCONFIG_CACHE` (deviations a, b); image 478 MB (deviation g) |
| 4 | Worker service and unit tests | Done; RLIMIT through `prlimit` (deviation b) |
| 5 | Compose: internal network, worker, gateway | Changed: gateway method check (deviation c) |
| 6 | `mt.render` | Changed: additional `console` field (E5, deviation d); extra env settings (deviation f) |
| 7 | Templates and builder | Changed: `ExamMeta.chapters` defaults to empty (deviation e); test `test_no_chapters_omits_the_chapter_label` added |
| 8 | Figure fixture, MT-M2 test changes | Done; the PNG script was not kept (section 4) |
| 9 | Golden, security, sandbox and build-render tests | Done; one extra security test for the gateway limit (deviation f) |
| 10 | Mutation controls | Done; run again in session 2 (section 3.3), because the session 1 outputs were lost |
| 11 | CI | Done; green run pending (section 3.5) |
| 12 | README | Done |
| 13 | Full local checks | Done (section 3.2) |
| 14 | Verify-line run (Giorgos) | Done (section 3.1) |
| 15 | Report and handoff | Done |

## 3. Verification evidence

Machine: Giorgos's WSL, Python 3.13.18, pytest 9.2.0, hypothesis 6.170.40, pytest-cov 7.1.0.

### 3.1 The Verify line (run by Giorgos in his own terminal)

**(a) Services**: `docker compose -f infra/compose/compose.yaml up -d --build --wait`. The build came from the cache; the long build log is cut here.

```
 => CACHED [texlive 4/4] RUN set -eu;     repo="";     for candidate in "https://ftp.math.utah.  0.0s
 ...
 => => naming to docker.io/library/mt-latex-worker:local                                         0.0s
[+] up 5/5
 ✔ Image mt-latex-worker:local  Built                                                             1.3s
 ✔ Container mt-latex-gateway-1 Healthy                                                           0.5s
 ✔ Container mt-postgres-1      Healthy                                                           0.5s
 ✔ Container mt-seaweedfs-1     Healthy                                                           0.5s
 ✔ Container mt-latex-worker-1  Healthy                                                           0.5s
```

**(b) Golden test, Greek-and-math stress document**: `uv run pytest tests/test_golden.py -v`

```
tests/test_golden.py::test_stress_page_count PASSED                                            [ 14%]
tests/test_golden.py::test_stress_text_per_page PASSED                                         [ 28%]
tests/test_golden.py::test_stress_has_no_missing_glyph PASSED                                  [ 42%]
tests/test_golden.py::test_control_missing_glyph_is_reported PASSED                            [ 57%]
tests/test_golden.py::test_control_wrong_or_reordered_phrase_fails PASSED                      [ 71%]
tests/test_golden.py::test_expected_file_format_errors PASSED                                  [ 85%]
tests/test_golden.py::test_escaped_metadata_prints_exactly PASSED                              [100%]

========================================= 7 passed in 2.02s ==========================================
```

**(c) `\write18` and `/etc/passwd`**: `uv run pytest tests/test_worker_security.py -v`

```
tests/test_worker_security.py::test_write18_does_not_run PASSED                                [  6%]
tests/test_worker_security.py::test_control_file_written_by_tex_is_seen PASSED                 [ 13%]
tests/test_worker_security.py::test_piped_input_does_not_run[echo PIPE-RAN] PASSED             [ 20%]
tests/test_worker_security.py::test_piped_input_does_not_run[cat /etc/passwd] PASSED           [ 26%]
tests/test_worker_security.py::test_etc_passwd_cannot_be_read[latex-input] PASSED              [ 33%]
tests/test_worker_security.py::test_etc_passwd_cannot_be_read[primitive-input] PASSED          [ 40%]
tests/test_worker_security.py::test_etc_passwd_cannot_be_read[openin-read] PASSED              [ 46%]
tests/test_worker_security.py::test_etc_passwd_cannot_be_read[relative-parent] PASSED          [ 53%]
tests/test_worker_security.py::test_absolute_path_cannot_be_written PASSED                     [ 60%]
tests/test_worker_security.py::test_compile_error_returns_the_log PASSED                       [ 66%]
tests/test_worker_security.py::test_endless_loop_times_out_and_worker_recovers PASSED          [ 73%]
tests/test_worker_security.py::test_oversized_bundle_is_limit_exceeded PASSED                  [ 80%]
tests/test_worker_security.py::test_bundle_over_the_gateway_limit_is_limit_exceeded PASSED     [ 86%]
tests/test_worker_security.py::test_unsafe_bundle_path_is_bad_request PASSED                   [ 93%]
tests/test_worker_security.py::test_not_a_tar_is_bad_request PASSED                            [100%]

======================================== 15 passed in 17.95s =========================================
```

**(d) No internet, container sandbox, gateway**: `uv run pytest tests/test_worker_sandbox.py -v`

```
tests/test_worker_sandbox.py::test_worker_networks_are_all_internal PASSED                     [  5%]
tests/test_worker_sandbox.py::test_worker_publishes_no_port PASSED                             [ 11%]
tests/test_worker_sandbox.py::test_worker_has_no_internet_and_no_other_services PASSED         [ 16%]
tests/test_worker_sandbox.py::test_control_probe_reaches_the_gateway_on_the_internal_network PASSED [ 22%]
tests/test_worker_sandbox.py::test_control_same_image_reaches_the_internet_on_the_bridge_network PASSED [ 27%]
tests/test_worker_sandbox.py::test_worker_container_settings PASSED                            [ 33%]
tests/test_worker_sandbox.py::test_worker_runs_as_non_root_on_a_read_only_root PASSED          [ 38%]
tests/test_worker_sandbox.py::test_normal_compile_shows_no_write_or_font_cache_problem PASSED  [ 44%]
tests/test_worker_sandbox.py::test_control_passwd_probe_detects_a_leak_without_paranoid_mode PASSED [ 50%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[GET-/] PASSED     [ 55%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[GET-/compile] PASSED [ 61%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[PUT-/compile] PASSED [ 66%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[POST-/healthz] PASSED [ 72%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[GET-/healthz/x] PASSED [ 77%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[POST-/compile/x] PASSED [ 83%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[GET-/anything] PASSED [ 88%]
tests/test_worker_sandbox.py::test_gateway_forwards_only_compile_and_healthz[GET-/../etc/passwd] PASSED [ 94%]
tests/test_worker_sandbox.py::test_control_forwarded_request_shows_in_the_worker_log PASSED    [100%]

========================================= 18 passed in 3.06s =========================================
```

**(e) The figure fixture compiles**: `uv run pytest tests/test_build_render.py -v -k figure`

```
tests/test_build_render.py::test_figure_fixture_compiles_with_its_png PASSED                   [ 50%]
tests/test_build_render.py::test_control_figure_exam_fails_without_the_asset PASSED            [100%]

================================== 2 passed, 1 deselected in 1.84s ===================================
```

**(f) Full suite with the coverage gate**: `HYPOTHESIS_PROFILE=ci uv run pytest --cov=src/mt --cov-report=term-missing --cov-fail-under=90`

```
collected 313 items

tests/test_architecture.py .........                                                           [  2%]
tests/test_build_render.py ...                                                                 [  3%]
tests/test_builder.py ....................                                                     [ 10%]
tests/test_check_licenses.py ...........                                                       [ 13%]
tests/test_constraints.py ..................................                                   [ 24%]
tests/test_exam.py ........                                                                    [ 27%]
tests/test_fixtures.py .............                                                           [ 31%]
tests/test_folders.py ..........................                                               [ 39%]
tests/test_golden.py .......                                                                   [ 41%]
tests/test_import_bank.py ...........                                                          [ 45%]
tests/test_item.py .........................                                                   [ 53%]
tests/test_migrations.py ....                                                                  [ 54%]
tests/test_render_client.py ..................                                                 [ 60%]
tests/test_repository.py ................                                                      [ 65%]
tests/test_selector.py ......................                                                  [ 72%]
tests/test_selector_properties.py ...                                                          [ 73%]
tests/test_storage.py ..............                                                           [ 77%]
tests/test_worker_bundle.py .................................                                  [ 88%]
tests/test_worker_imports.py ...                                                               [ 89%]
tests/test_worker_sandbox.py ..................                                                [ 95%]
tests/test_worker_security.py ...............                                                  [100%]

Name                                             Stmts   Miss  Cover   Missing
------------------------------------------------------------------------------
src/mt/bank/migrations/env.py                       15      3    80%   21, 27-28
src/mt/builder/build.py                             96      0   100%
src/mt/builder/escape.py                            12      0   100%
src/mt/builder/layout.py                            20      0   100%
src/mt/render/client.py                             84      0   100%
src/mt/storage/s3.py                                87      1    99%   113
(all other files 100%)
------------------------------------------------------------------------------
TOTAL                                              917      4    99%
Required test coverage of 90% reached. Total coverage: 99.56%
======================================== 313 passed in 38.79s ========================================
```

**(g) Image size**: `docker image ls mt-latex-worker:local`

```
IMAGE                   ID             DISK USAGE   CONTENT SIZE   EXTRA
mt-latex-worker:local   7a4326ad4978        478MB          125MB    U
```

### 3.2 Full local checks (plan step 13, run by the worker session on Giorgos's machine)

```
$ uv sync --locked
Resolved 64 packages in 12ms
Checked 62 packages in 13ms
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
73 files already formatted
$ uv run mypy
Success: no issues found in 60 source files
$ uv run mt check-licenses
check-licenses: 29 item(s) OK
$ docker compose -f infra/compose/compose.yaml up -d --build --wait
latex-gateway   Up 21 seconds (healthy)
latex-worker    Up 24 seconds (healthy)
postgres        Up 23 seconds (healthy)
seaweedfs       Up 24 seconds (healthy)
$ HYPOTHESIS_PROFILE=ci uv run pytest --cov=src/mt --cov-report=term-missing --cov-fail-under=90
Required test coverage of 90% reached. Total coverage: 99.56%
============================= 313 passed in 38.11s =============================
```

No failures: step 13 needed no code fix.

### 3.3 Mutation controls (plan step 10, run by the worker session on Giorgos's machine)

Each change was made in a file with no uncommitted changes and undone with `git checkout -- <file>`. After each revert, `git status --short` showed only ` M tests/test_builder.py`, the new unit test.

**M1: shell escape turned on.** `worker/latex_worker/compiler.py`: `"-no-shell-escape"` → `"-shell-escape"`, then `up -d --build --wait`.

```
$ uv run pytest tests/test_worker_security.py -k "write18 or piped" -v
tests/test_worker_security.py::test_write18_does_not_run FAILED          [ 33%]
tests/test_worker_security.py::test_piped_input_does_not_run[echo PIPE-RAN] FAILED [ 66%]
tests/test_worker_security.py::test_piped_input_does_not_run[cat /etc/passwd] FAILED [100%]
E       AssertionError: assert 'SHELL-BLOCKED' in 'SHELL-RAN1'
  (console: " \write18 enabled." ... "(|echo PIPE-RAN) [1]")
  (log: "(|cat /etc/passwd" ... "l.17 _ apt:x:42:65534::/nonexistent:/usr/sbin/nologin")
======================= 3 failed, 12 deselected in 1.02s =======================
```

Reverted, rebuilt with `--build`:

```
tests/test_worker_security.py::test_write18_does_not_run PASSED          [ 33%]
tests/test_worker_security.py::test_piped_input_does_not_run[echo PIPE-RAN] PASSED [ 66%]
tests/test_worker_security.py::test_piped_input_does_not_run[cat /etc/passwd] PASSED [100%]
======================= 3 passed, 12 deselected in 0.98s =======================
```

**M2: `internal: true` removed from the `latex` network.** Compose cannot change an existing network, so the sequence was `down` (without `-v`, so the data volumes were kept), then `up -d --wait`.

```
$ uv run pytest tests/test_worker_sandbox.py -k "all_internal or no_internet" -v
tests/test_worker_sandbox.py::test_worker_networks_are_all_internal FAILED [ 50%]
tests/test_worker_sandbox.py::test_worker_has_no_internet_and_no_other_services FAILED [100%]
E           assert False is True
E           AssertionError: example.com:443: ok
======================= 2 failed, 16 deselected in 2.58s =======================
```

Reverted, then `down` (without `-v`) and `up -d --wait`:

```
tests/test_worker_sandbox.py::test_worker_networks_are_all_internal PASSED [ 50%]
tests/test_worker_sandbox.py::test_worker_has_no_internet_and_no_other_services PASSED [100%]
======================= 2 passed, 16 deselected in 0.29s =======================
```

**M3: title and course not escaped.** `src/mt/builder/build.py` `_header`: `escape_text` kept only for the info line.

```
$ uv run pytest tests/test_golden.py::test_escaped_metadata_prints_exactly tests/test_builder.py::test_metadata_is_escaped_in_both_files -v
tests/test_golden.py::test_escaped_metadata_prints_exactly FAILED        [ 50%]
tests/test_builder.py::test_metadata_is_escaped_in_both_files FAILED     [100%]
E           mt.render.client.RenderError: compile_error: xelatex exit code 1
E       assert '\\mtheader{Τεστ \\#1 \\& 50\\%}{...}' in '... \\mtheader{Τεστ #1 & 50%}{...} ...'
============================== 2 failed in 0.78s ===============================
```

Reverted:

```
tests/test_golden.py::test_escaped_metadata_prints_exactly PASSED        [ 50%]
tests/test_builder.py::test_metadata_is_escaped_in_both_files PASSED     [100%]
============================== 2 passed in 0.80s ===============================
```

The tests also have built-in controls that run on every test run: a CJK glyph is reported missing; a wrong or reordered phrase is caught; the `\IfFileExists` probe sees a file TeX writes in the job dir; `openin_any=a` leaks `/etc/passwd`; the same image reaches the internet on the bridge network; the probe reaches the gateway; a forwarded request shows in the worker log; the exam with the figure fails without its asset; a third-party import is caught.

### 3.4 TeX Live repository used

The local builds here came from the cache, so they do not print the repo line again (Q3: no local cold build). The PR's first CI run is a cold build. Giorgos will take the line `TeX Live repository used: …` from that CI log. `TL_REPO_FALLBACK` is in `worker/Dockerfile` (line 12, default `https://ftp.tu-chemnitz.de/pub/tug/historic/systems/texlive/2025/tlnet-final`).

- Repository used in CI: `<to be filled from the CI log>`

### 3.5 CI green on the pull request

- PR: `<to be filled>`
- Green `ci` run: `<to be filled>`

## 4. Deviations

From the worker plan (all accepted by Giorgos, 2027-01-02):

- **(a) Font cache built in the runtime stage.** The plan built the fontconfig file and cache in the build stage and copied them into the runtime image. Here the runtime stage installs the `fontconfig` package (it has `fc-cache` and `fc-list`, not only `libfontconfig1`), copies `fonts.conf` to `/etc/fonts/conf.d/09-texlive.conf`, runs `fc-cache -s` and checks `fc-list` for Libertinus Serif. The result is the same: a system cache on the read-only root, and no font-cache write at run time (checked by the warm-up and by `test_normal_compile_shows_no_write_or_font_cache_problem`).
- **(b) No `FONTCONFIG_CACHE`; RLIMIT through `prlimit`.** Fontconfig writes are sent to the tmpfs through `XDG_CACHE_HOME=/tmp/.cache`, and `FONTCONFIG_CACHE` is not set. The CPU and file-size limits are set with `prlimit` (util-linux) in the command line, not with `resource.setrlimit`.
- **(c) Gateway method check.** `if ($request_method != POST) { return 405; }` (and GET for `/healthz`) instead of `limit_except POST { deny all; }`, which answers 403. The gateway test accepts 400, 404 or 405 and checks that the request never reaches the worker.
- **(d) `console` field in MT-I3 v1**: escalation E5 (section 5).
- **(e) `ExamMeta.chapters` defaults to empty**, not «Κεφ. 2, 3» as in A4. A fixed label would be wrong for an exam on one chapter, and the callers pass the chapters of the constraints. When `chapters` is empty, the header has no chapter part (no bare «Κεφ.»). The test is `test_no_chapters_omits_the_chapter_label`.
- **(f) Small additions.** `RenderSettings.from_env` also reads `MT_WORKER_PORT` (for the default URL) and `MT_WORKER_HTTP_TIMEOUT_S`. The security tests also cover a bundle over the gateway's own 21 MiB limit. The sandbox test probes 8.8.8.8:53 as well.
- **(g) Image size 478 MB** on disk (125 MB content size), a little over the plan's estimate of 350-450 MB.
- **PNG script not kept.** The plan put the script that draws the PNG in this report's appendix. The PNG is original, drawn by a stdlib-only script that was not kept; license own.
- **Step 10 run again.** The session 1 outputs of the mutation controls were lost. The three controls were run again in session 2 (section 3.3).

From `PLAN.md`: templates in `src/mt/builder/templates/`, not `templates/latex/` (architecture section 12). This was decided by Giorgos and the Master.

## 5. Escalations and open questions

- **E1 (accepted, dev/CI):** the loopback `latex-gateway` proxies only `POST /compile` and `GET /healthz`. Production (MT-M6) has none; there `app` joins the `latex` network.
- **E2 (accepted):** `bad_request` (HTTP 400) is part of MT-I3 v1.
- **E3 (open, not in MT-M3):** Θέμα Α with a ορισμός (Α1 ορισμός 5 / Α2 απόδειξη 10 / Α3 Σ-Λ 10). It needs a change to D1 and `TB1_EXAM` and a way to mark definition items (MT-I1 or MT-D15). The Master may schedule it after TB-1.
- **E4 (accepted):** the MT-I3 v1 wire format of the worker plan.
- **E5 (additive field in MT-I3 v1; Giorgos reports that the Master accepts it, to be recorded by the Master):**
  - The worker's responses, `200 ok` and every error, carry `console`: the XeLaTeX terminal output. It is a string and may be empty.
  - `RenderResult` is `(pdf, log, console)`, and `console` defaults to `""`.
  - Reason: fontconfig and missing-glyph messages also appear on the terminal. The glyph and sandbox-setup checks read both the log and `console`.
- Open: none beyond E3.

## 6. Files changed

| File | Change |
|---|---|
| `CLAUDE.md` | mode 100755 → 100644 |
| `pyproject.toml`, `uv.lock` | httpx (main), pypdf (dev), pytest `pythonpath`, mypy `worker`, marker text |
| `.github/workflows/ci.yml` | buildx and build-push with the GHA cache; timeout 30 min |
| `README.md` | worker, gateway, `MT_WORKER_URL`, `--build` |
| `infra/compose/compose.yaml` | `latex` internal network, `latex-worker`, `latex-gateway` |
| `worker/Dockerfile`, `worker/.dockerignore`, `worker/texlive.profile`, `worker/tl-packages.txt`, `worker/texmf.cnf`, `worker/fonts.conf` | worker image |
| `worker/latex_worker/{__init__,__main__,bundle,compiler,server}.py` | worker service |
| `src/mt/render/{__init__,client}.py` | Renderer client |
| `src/mt/builder/{__init__,build,escape,layout}.py` | builder |
| `src/mt/builder/templates/{exam,key}.tex` | templates (package data) |
| `fixtures/items/ch2-theme2-fig-01/{item.yaml,body.tex,number-line.png}` | figure fixture |
| `tests/conftest.py` | `render_settings`, `renderer` fixtures |
| `tests/docker_helpers.py`, `tests/pdf_helpers.py` | test helpers |
| `tests/golden/stress.tex`, `tests/golden/stress.expected.txt` | golden document and expected phrases |
| `tests/test_worker_bundle.py`, `tests/test_worker_imports.py`, `tests/test_render_client.py`, `tests/test_builder.py` | new unit tests |
| `tests/test_golden.py`, `tests/test_worker_security.py`, `tests/test_worker_sandbox.py`, `tests/test_build_render.py` | new integration tests |
| `tests/test_fixtures.py` | count 29, figure test |
| `tests/test_import_bank.py` | CLI tests use fixtures without assets; counts 29 elsewhere |
| `.agents/reports/MT-M3-report.md` | this report |
