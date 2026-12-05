# MT-M1 report — Repo skeleton, domain and CI

## 1. Milestone ID

`MT-M1 — Repo skeleton, domain and CI` (TB-1). Base: `main` at `155cc06`. Branch: `feat/mt-m1-repo-skeleton`, commit `e82b50b`. Merged into `main` as `8af5b05`.

## 2. What was done

- **uv project** (`pyproject.toml`, `.python-version` = 3.13, hatchling, `src/` layout) with `uv.lock` (37 packages, generated on Giorgos's machine). Script `mt = "mt.cli:main"`.
- **Tooling:** ruff (lint + format), mypy strict on `src/` (tests relaxed), pytest, pytest-cov. pre-commit with local `uv run` hooks for ruff check, ruff format, mypy and check-licenses.
- **Package layout:** `mt.domain`, `mt.selector` (stub), `mt.builder` (stub), `mt.bank`, `mt.cli`. No other section-3 module was created.
- **Domain, Item schema v1** (`domain/item.py`): enums `ItemKind`, `ItemCategory`, `ItemStatus`; `Item` with every section 4.1 field, `extra="forbid"`, frozen. `chapters` is a computed `@property`, never stored or serialized. `answer_latex` is allowed only for `category == own` (D11). `difficulty` is a strict int from 1 to 3.
- **Domain, codes** (`domain/codes.py`): chapter `^(E|[1-9][0-9]*)$`; section `^(E|[1-9][0-9]*)\.[1-9][0-9]*$`. Item and Constraints use the same patterns.
- **Domain, Constraints v1** (`domain/constraints.py` and `domain/schemas/constraints.v1.schema.json`, Draft 2020-12, hand-written source of truth). Parity tests run the same 8 valid and 23 invalid examples through `jsonschema` and Pydantic. Only Pydantic checks `min ≤ max`, and a test documents this.
- **License rule** (`domain/licenses.py`): `own`, `CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`.
- **Item-folder loader** (`bank/folders.py`): `load_item` and `load_items`. Every problem is collected and names its folder. Asset file names become object keys `items/<item_id>/<filename>`, and the loader also returns a key → local path map for MT-M2.
- **`mt check-licenses`** (`cli/`): argparse, scans `fixtures/` by default, exit 1 on any violation. Also runs as a pre-commit hook on `^fixtures/`.
- **Module dependency check** (`tests/test_architecture.py`): an AST scan of `domain`, `selector` and `builder` against the `mt` I/O modules and the I/O libraries.
- **28 synthetic fixtures** in `fixtures/items/`: license `own`, `[FIXTURE]` marker, content written for the tests.
- **Compose** (`infra/compose/compose.yaml`): `postgres:17` and `chrislusf/seaweedfs:3.80` with healthchecks, ports bound to 127.0.0.1.
- **GitHub Actions** (`.github/workflows/ci.yml`): job `ci` on `pull_request` and `push` to `main`. Runs lint, types, licenses, Compose up, then pytest with `--cov-fail-under=90`.
- **README:** CI badge and a Development section.

Test count: 0 before, 117 after. Coverage: 100% (260 statements).

### Appendix: approved worker plan

| # | Step | Status |
|---|---|---|
| 1 | Baseline commit | Done |
| 2 | uv project and tooling config | Changed: `types-jsonschema` added; ruff ignores RUF001–003; coverage gate moved to the CI command (Giorgos) |
| 3 | Package skeleton | Done |
| 4 | Item schema v1 | Changed: chapter codes `E` or a positive integer (Giorgos); strict `difficulty` |
| 5 | Constraints v1 and JSON Schema file | Changed: chapter and section code patterns (Giorgos); strict `seed` |
| 6 | Fixture license rule | Done |
| 7 | Item-folder loader | Changed: asset object keys and key → path map (Giorgos) |
| 8 | `mt check-licenses` and hook | Done |
| 9 | Module dependency check | Done; `importlib` limit in the docstring (Giorgos) |
| 10 | Synthetic fixtures | Changed: 28 items, each chapter fills every slot (Giorgos) |
| 11 | Compose | Done; port overrides `MT_POSTGRES_PORT`, `MT_S3_PORT` added |
| 12 | GitHub Actions | Changed: also runs on push to `main` (Giorgos) |
| 13 | README | Changed: CI badge added (Giorgos) |
| 14 | Deliver patch, verify file, audit guide | Done |

## 3. Verification evidence

All outputs come from Giorgos's machine (WSL, Python 3.13.18), run on 2026-12-05.

**Verify line:** CI is green on a pull request. One CI test proves that a fixture with license `iep-terms` fails `check-licenses`. One test proves that `selector` cannot import an I/O module. `uv run pytest` passes locally with Compose up.

### 3.1 CI green on a pull request

- PR: `https://github.com/GeorgiosPapadakis/math-test-generator/pull/4`
- Green `ci` run: `https://github.com/GeorgiosPapadakis/math-test-generator/actions/runs/47448558006`

Evidence from Giorgos's screenshot of the PR page (2026-12-05):
- Commit `e82b50b` ("feat: add MT-M1 repo skeleton, domain models and CI") has a green check.
- Merge box: "1 check passed": `ci`.
- "GeorgiosPapadakis merged commit `8af5b05` into `main`". "Pull request successfully merged and closed."

### 3.2 Patch and environment

```
$ git rev-parse --short HEAD
155cc06
$ sha256sum MT-M1.patch
d2b8b4a6813a4bdc988474bef24a02adc59357a4f27097f6b9e1b3857e134452
$ git apply --check MT-M1.patch          # no output
$ git add -A && git diff --cached --stat | tail -1
 99 files changed, 1717 insertions(+), 1 deletion(-)
$ uv lock && uv sync --locked
Resolved 37 packages in 472ms
Installed 36 packages in 50ms           # pydantic 2.14.4, pytest 9.2.0, mypy 2.4.1, ruff 0.17.6, pre-commit 4.7.0
$ uv run mt --help
usage: mt [-h] {check-licenses} ...
```

### 3.3 Lint, types, licenses

```
$ uv run ruff check .
All checks passed!
$ uv run ruff format --check .
30 files already formatted
$ uv run mypy
Success: no issues found in 20 source files
$ uv run mt check-licenses
check-licenses: 28 item(s) OK
```

### 3.4 Compose up, full suite with the coverage gate

```
$ docker compose -f infra/compose/compose.yaml up -d --wait
 ✔ Container mt-seaweedfs-1       Healthy
 ✔ Container mt-postgres-1        Healthy
$ uv run pytest --cov=mt --cov-report=term-missing --cov-fail-under=90
collected 117 items
TOTAL                            260      0   100%
Required test coverage of 90% reached. Total coverage: 100.00%
117 passed in 0.77s
```

### 3.5 The two named tests

```
$ uv run pytest -v tests/test_check_licenses.py::test_iep_terms_fixture_fails_check_licenses tests/test_architecture.py
tests/test_check_licenses.py::test_iep_terms_fixture_fails_check_licenses PASSED
tests/test_architecture.py::test_pure_core_imports_no_io_module PASSED
tests/test_architecture.py::test_selector_cannot_import_io_module[import mt.storage\n] PASSED
tests/test_architecture.py::test_selector_cannot_import_io_module[from mt.storage import ObjectStore\n] PASSED
tests/test_architecture.py::test_selector_cannot_import_io_module[from mt import bank\n] PASSED
tests/test_architecture.py::test_selector_cannot_import_io_module[from ..render import client\n] PASSED
tests/test_architecture.py::test_selector_cannot_import_io_module[from .. import llm\n] PASSED
tests/test_architecture.py::test_selector_cannot_import_io_module[import sqlalchemy.orm\n] PASSED
tests/test_architecture.py::test_selector_cannot_import_io_module[def f():\n    import httpx\n] PASSED
tests/test_architecture.py::test_control_pure_imports_are_allowed PASSED
10 passed in 0.11s
```

### 3.6 Control runs: the named tests can fail

`iep-terms` added to the allowed list:
```
FAILED tests/test_check_licenses.py::test_iep_terms_fixture_fails_check_licenses - AssertionError: assert 0 == 1
1 failed, 10 passed in 0.13s
```

`import mt.storage` appended to `src/mt/selector/__init__.py`:
```
E         Left contains one more item: 'mt/selector/__init__.py imports mt.storage'
FAILED tests/test_architecture.py::test_pure_core_imports_no_io_module
1 failed, 8 passed in 0.05s
```

After restoring both files:
```
$ git diff --name-only; echo "---"; uv run pytest -q
---
117 passed in 0.25s
```

### 3.7 pre-commit

```
$ uv run pre-commit run --all-files
ruff check...............................................................Passed
ruff format..............................................................Passed
mypy.....................................................................Passed
fixture licenses (MT-D6).................................................Passed
```

The hooks also passed on `git commit` (`e82b50b`, 100 files changed: the 99 from the patch plus `uv.lock`).

## 4. Deviations

From `PLAN.md`:
1. **Fixture count.** The PLAN says "3-4 synthetic fixtures per slot". MT-M1 has 28: per chapter (2 and 3), 6 `true_false`, 2 `proof`, 2 `theme_2`, 2 `theme_4` with difficulty 1 and 2 `theme_4` with difficulty 2–3. Reason: Θέμα Α needs 5 objective items (D1), so 3–4 could not fill one exam; each chapter alone must also fill every slot. Decided by Giorgos.
2. **Process.** The PR was squash-merged before this report and the Master's files were added (PLAN 0.1 steps 7–9). The report needs a follow-up PR.

From the worker plan (all approved by Giorgos unless marked):
3. Constraints v1 detail shapes: `chapters` is unique, at least 1, each `E` or a positive integer; section codes are `<chapter>.<n>`; `difficulty` is `{theme: {min?, max?}}` with values 1–3; `pin_items` is `{theme: [uuid]}`; `seed` is an integer from 0 to 2^63−1; `additionalProperties: false`.
4. `item.yaml` `assets` lists relative file names; `Item.assets` holds `items/<item_id>/<filename>`.
5. The coverage gate (`--cov-fail-under=90`) runs in the CI command, not in pytest `addopts`.
6. CI also runs on push to `main`. CI badge added to the README.
7. *(Worker, not in the plan)* `types-jsonschema` dev dependency, so mypy can type the parity test.
8. *(Worker, not in the plan)* ruff ignores RUF001–RUF003, because Greek letters are domain text.
9. *(Worker, not in the plan)* `difficulty` and `seed` are strict ints: `true` and `"2"` are rejected, not converted, matching the JSON Schema.
10. *(Worker, not in the plan)* Compose has port overrides (`MT_POSTGRES_PORT`, `MT_S3_PORT`) and a dev-only Postgres password override (`MT_POSTGRES_PASSWORD`).

## 5. Escalations and open questions

No escalation was needed. Frozen interfaces were filled in, not changed. Open points for the Master:

1. **MT-I2 detail.** Please confirm deviation 3 (the Constraints v1 shapes) and record it on the MT-I2 node.
2. **Section depth.** Section codes allow one level only (`3.2`, not `3.2.1`). If the syllabus needs sub-paragraphs, that is a change to MT-I1 and MT-I2.
3. **Required check.** Per the PLAN status note, add `ci` as a required status check in the `main rule` ruleset now that CI has a green run.
4. **Report after merge.** The report needs a follow-up PR (deviation 2).
5. **SeaweedFS readiness.** The healthcheck tests the master port (9333), not the S3 port. S3 runs without credentials and has no buckets yet. MT-M2 (`storage`) should add credentials, buckets and an S3 readiness check.
6. **Dependency check limit.** Dynamic imports (`importlib.import_module`, `__import__`) are not detected. The test docstring says so; code review covers them.
7. **Content task MT-C1.** Real seed items must follow the folder format. Section codes must be quoted in YAML (`"3.1"`), because unquoted they parse as floats and are rejected.

Worker effort was not timed. It stayed inside the approved plan, with no sign of passing 1.5x the estimate.

## 6. Files changed

```
.github/workflows/ci.yml
.pre-commit-config.yaml
.python-version
README.md                                         (modified)
fixtures/items/<28 item folders>/                 (72 files: item.yaml, body.tex, answer.tex for own items)
infra/compose/compose.yaml
pyproject.toml
uv.lock                                           (generated on Giorgos's machine)
src/mt/__init__.py
src/mt/bank/__init__.py
src/mt/bank/folders.py
src/mt/builder/__init__.py
src/mt/cli/__init__.py
src/mt/cli/licenses.py
src/mt/domain/__init__.py
src/mt/domain/codes.py
src/mt/domain/constraints.py
src/mt/domain/item.py
src/mt/domain/licenses.py
src/mt/domain/schemas/constraints.v1.schema.json
src/mt/selector/__init__.py
tests/__init__.py
tests/conftest.py
tests/test_architecture.py
tests/test_check_licenses.py
tests/test_constraints.py
tests/test_fixtures.py
tests/test_folders.py
tests/test_item.py
```
