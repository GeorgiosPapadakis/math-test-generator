# MT-M2 report — Bank persistence, import and selector

## 1. Milestone ID

`MT-M2 — Bank persistence, import and selector` (TB-1). Base: `main` at `0fa9c83`.
Branch: `feat/mt-m2-bank-selector`. Commit: ba8d411 (merged as 4bdd87f).
Delivered as three patches, applied in order on Giorgos's machine:

| Patch | sha256 | Content |
|---|---|---|
| `MT-M2.patch` | `a4fd04b1d13855f51f7695aabbecb625a8b85886cbea2316d2deae977ad9331f` | the milestone |
| `MT-M2-fix1.patch` | `f063099e03087fdd2874072ad7ec4db4254f8c1c0fa99269e60ea3a4d2557e0a` | key check, SeaweedFS slots, test side effect |
| `MT-M2-fix2.patch` | `90f660ff7e6f3019528536a136305e9dbeddb6761e5a309f74ed7df6b7bbb68c` | coverage measured by path |

## 2. What was done

- **Exam template** (`domain/exam.py`): `Slot`, `ExamSpec`, `SlotSelection` and `Selection` (frozen Pydantic). `TB1_EXAM` encodes D1: `A-objective` 5 × `true_false` (MT-D15), `A-proof` 1 × `proof`, `B` 1 × `theme_2`, `C` 1 × `theme_4` difficulty 1, `D` 1 × `theme_4` with difficulty **not 1** (2, 3 or null; Giorgos's decision, see section 4). `Selection` holds the seed and the ordered item ids per slot, so it can be stored as JSON in MT-M4.
- **Selector** (`selector/select.py`): `select(constraints, candidates, seed, spec=TB1_EXAM) -> Selection`. Rules C1–C5 as approved (section 2 appendix). Pure: imports only `mt.domain` and `random`. Errors: `SelectionError` ← `UnfillableSlotError(slot, theme, needed, available)` and `InvalidPinError(item_id, theme, reason)`. A seed that differs from `constraints.seed` and duplicate candidate ids raise `ValueError`.
- **Tables and migration** (`bank/models.py`, `bank/migrations/`, `alembic.ini`): `items` stores Item v1 (no `chapters` column) with CHECK constraints on `kind`, `category`, `status`, `difficulty` 1–3, `cardinality(sections) >= 1` and `answer_latex IS NULL OR category = 'own'` (D11); index on `status`; partial unique index `uq_items_external_id` (`WHERE external_id IS NOT NULL`). `item_status_events`: identity id, `item_id` FK, `from_status` (null on creation), `to_status`, `subject`, `at timestamptz default now()`. One revision, `0001`. A naming convention keeps constraint names stable.
- **DB settings** (`bank/db.py`): `MT_DATABASE_URL`, else the Compose defaults (`MT_POSTGRES_PASSWORD`, `MT_POSTGRES_PORT`). No `config` module (Q4).
- **Repository** (`bank/repository.py`): `ItemRepository` with `get`, `list_published` (ordered by id), `statuses`, `count`, `status_events` and `upsert_published(item, subject) -> UpsertResult`. Import rule (Q1): a new id is inserted as `published` with one `None → published` event; an existing `published` item gets its content updated (no event); an item with any other status is untouched and reported as `SKIPPED` with its status. The folder's own `status` value is ignored.
- **Storage** (`storage/`): `ObjectStore` protocol, one per bucket, four key-only methods (`put`, `get`, `exists`, `presign_get`) (Q5). `S3ObjectStore` (boto3, path-style, SigV4), `S3Settings.from_env()` (`MT_S3_ENDPOINT`, `MT_S3_ACCESS_KEY`, `MT_S3_SECRET_KEY`, `MT_S3_REGION`, `MT_S3_PORT`), `BUCKETS = ("assets", "bank-source", "generations")`, `ensure_buckets`, `wait_ready` (authenticated `list_buckets`; fails at once on an auth error), `download_prefix` (outside the protocol; rejects unsafe keys before any write).
- **Importer and CLI** (`bank/importer.py`, `cli/__init__.py`): `mt import-bank <path | s3://bucket/prefix> [--subject S]` (default `$MT_IMPORT_SUBJECT` or `giorgos`, Q2). Order: validate all folders → upload assets to `assets` **before** the DB transaction (docstring explains the orphan policy, addition 3) → upsert all items in one transaction. Assets of skipped items are not uploaded. One-line summary, for example `28 item(s): 0 inserted, 0 updated, 28 unchanged, 0 skipped; 0 asset file(s) uploaded`; skipped items are counted as `N skipped (status: X n)`. Exit 1 with all folder problems on stderr, or a hint to run `alembic upgrade head` when the tables are missing.
- **Compose**: SeaweedFS writes `/tmp/s3.json` (one identity) from `MT_S3_ACCESS_KEY` / `MT_S3_SECRET_KEY` (dev-only defaults) and runs `weed server -dir=/data -volume.max=100 -s3 -s3.config=/tmp/s3.json`. Healthcheck: master port and S3 `/healthz`. Image tag unchanged (`3.80`).
- **Tests**: `mt_test` and `mt_test_empty` databases recreated per session (the dev database `mt` is never touched); throw-away `test-…` buckets; Hypothesis profile `ci` (`deadline=None`, `max_examples=200`, `print_blob=True`), selected in CI with `HYPOTHESIS_PROFILE: ci` (addition 2). Integration tests are marked `integration` and fail, never skip, when the services are down.
- **CI**: `HYPOTHESIS_PROFILE: ci`; coverage measured with `--cov=src/mt` (section 4).
- **README**: `alembic upgrade head`, `mt import-bank` and the import rule.

Test count: 117 before, 195 after. Coverage: 99.43% (699 statements, 4 missed).

### Appendix: approved worker plan

| # | Step | Status |
|---|---|---|
| 1 | Baseline commit | Done |
| 2 | Dependencies, `integration` marker | Done |
| 3 | Domain exam types, `TB1_EXAM` | Changed: Θέμα Δ = difficulty not 1 (Q3) |
| 4 | Selector, rules C1–C5, errors | Done |
| 5 | Property tests P1–P3 and mutation controls | Done; `ci` profile added (addition 2) |
| 6 | Storage: protocol, S3 store, settings, buckets, readiness, `download_prefix` | Done; key-check bug fixed in fix1 |
| 7 | Compose S3 credentials and readiness | Done; `-volume.max=100` added in fix1 |
| 8 | Models, migration `0001`, `alembic.ini` | Done; partial unique index on `external_id` (addition 1) |
| 9 | Repository | Changed: upsert follows the Q1 rule (skip non-published) |
| 10 | Importer and `mt import-bank` | Done; `--subject` from `MT_IMPORT_SUBJECT` (Q2), docstring (addition 3) |
| 11 | Test plumbing (own DB, throw-away buckets) | Done |
| 12 | README | Done |
| 13 | Patch, verify file, audit guide | Done; plus fix1 and fix2 |

## 3. Verification evidence

All outputs come from Giorgos's machine (WSL, Python 3.13.18, pytest 9.2.0, hypothesis 6.170.40, pytest-cov 7.1.0) after all three patches. Commands come from `MT-M2-verify.md`.

### 3.1 CI green on the pull request

- PR: `https://github.com/GeorgiosPapadakis/math-test-generator/pull/6`
- Green `ci` run: `https://github.com/GeorgiosPapadakis/math-test-generator/actions/runs/49038124759/job/150837750937`

### 3.2 Services: S3 credentials, readiness and volume slots

```
$ docker compose -f infra/compose/compose.yaml down -v && docker compose -f infra/compose/compose.yaml up -d --wait
 ✔ Container mt-seaweedfs-1 Healthy                                                              24.6s
 ✔ Container mt-postgres-1  Healthy                                                               3.1s
$ docker compose -f infra/compose/compose.yaml exec seaweedfs wget -qO- http://127.0.0.1:9333/dir/status
{"Topology":{"Max":100,"Free":100,...},"Version":"30GB 3.80 7b3c0e937"}
$ curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8333/assets
403
```

The S3 `/healthz` healthcheck works on 3.80 (container Healthy), so the agreed fallback was not needed. Anonymous requests are refused (403), and signed requests work (sections 3.4, 3.5).

### 3.3 Lint, types, licenses, migrations

```
$ uv run ruff check . && uv run ruff format --check .
All checks passed!
51 files already formatted
$ uv run mypy && uv run mt check-licenses
Success: no issues found in 40 source files
check-licenses: 28 item(s) OK
$ uv run alembic upgrade head && uv run alembic current
0001 (head)
```

### 3.4 Full suite with the coverage gate

```
$ HYPOTHESIS_PROFILE=ci uv run pytest --cov=src/mt --cov-report=term-missing --cov-fail-under=90
collected 195 items
tests/test_architecture.py .........
tests/test_check_licenses.py ...........
tests/test_constraints.py ..................................
tests/test_exam.py ........
tests/test_fixtures.py ............
tests/test_folders.py ..........................
tests/test_import_bank.py ...........
tests/test_item.py .........................
tests/test_migrations.py ....
tests/test_repository.py ................
tests/test_selector.py ......................
tests/test_selector_properties.py ...
tests/test_storage.py ..............
src/mt/bank/migrations/env.py                       15      3    80%   21, 27-28
src/mt/bank/migrations/versions/v0001_items.py      23      0   100%
src/mt/storage/s3.py                                87      1    99%   113
TOTAL                                              699      4    99%
Required test coverage of 90% reached. Total coverage: 99.43%
======================================== 195 passed in 12.41s ========================================
```

Every other file is at 100%. The 4 missed lines: `env.py` 21 (offline mode, rejected on purpose), 27–28 (default engine; the tests pass their own connection) and `s3.py` 113 (`wait_ready` after an S3 error that is neither an auth error nor a connection error). See section 5.

### 3.5 The Verify line

```
$ HYPOTHESIS_PROFILE=ci uv run pytest -v tests/test_import_bank.py::test_import_fixtures_twice_same_row_count tests/test_selector_properties.py
hypothesis profile 'ci' -> deadline=None, print_blob=True, max_examples=200
tests/test_import_bank.py::test_import_fixtures_twice_same_row_count PASSED                    [ 25%]
tests/test_selector_properties.py::test_p1_same_seed_same_result_in_any_order PASSED           [ 50%]
tests/test_selector_properties.py::test_p2_selected_items_are_published_and_inside_the_chapters PASSED [ 75%]
tests/test_selector_properties.py::test_p3_empty_slot_raises_named_error PASSED                [100%]
========================================= 4 passed in 4.19s ==========================================
```

The same check by hand, on the development database:

```
$ uv run mt import-bank fixtures/items
import-bank: 28 item(s): 28 inserted, 0 updated, 0 unchanged, 0 skipped; 0 asset file(s) uploaded
$ uv run mt import-bank fixtures/items
import-bank: 28 item(s): 0 inserted, 0 updated, 28 unchanged, 0 skipped; 0 asset file(s) uploaded
$ docker compose -f infra/compose/compose.yaml exec postgres psql -U mt -d mt -tAc "select count(*) from items" -c "select count(*) from item_status_events"
28
28
```

Single-chapter selections on the fixtures (MT-M1 gate note): `test_selector.py::test_fixtures_fill_an_exam` with `[chapters0]` (`["2"]`), `[chapters1]` (`["3"]`) and `[chapters2]` (`["2", "3"]`) pass as part of 3.4.

### 3.6 Control runs: the Verify-line tests can fail

Each run breaks one rule, runs the tests, then restores the file from the index.

```
# 9a: selector without the published filter
$ sed -i 's/item.status is ItemStatus.PUBLISHED/True/' src/mt/selector/select.py
$ uv run pytest -q tests/test_selector_properties.py; git checkout -- src/mt/selector/select.py
E               AssertionError: assert <ItemStatus.DRAFT: 'draft'> is <ItemStatus.PUBLISHED: 'published'>
E           AssertionError: slot A-proof is empty but select() succeeded
FAILED tests/test_selector_properties.py::test_p2_selected_items_are_published_and_inside_the_chapters
FAILED tests/test_selector_properties.py::test_p3_empty_slot_raises_named_error
2 failed, 1 passed in 3.53s

# 9b: unseeded random generator
$ sed -i 's/rng = random.Random(seed)/rng = random.Random()/' src/mt/selector/select.py
$ uv run pytest -q tests/test_selector_properties.py; git checkout -- src/mt/selector/select.py
FAILED tests/test_selector_properties.py::test_p1_same_seed_same_result_in_any_order - AssertionError: assert Selection(see...0000009'),)))) == Selection(see...0000009'),))))
1 failed, 2 passed in 3.23s

# 9c: import always inserts
$ sed -i 's/        if row is None:/        if True:/' src/mt/bank/repository.py
$ uv run pytest -q tests/test_import_bank.py::test_import_fixtures_twice_same_row_count; git checkout -- src/mt/bank/repository.py
E       AssertionError: assert 1 == 0
import-bank: (psycopg.errors.UniqueViolation) duplicate key value violates unique constraint "pk_items"
FAILED tests/test_import_bank.py::test_import_fixtures_twice_same_row_count - AssertionError: assert 1 == 0
1 failed, 1 warning in 0.48s

# restore check
$ git diff --name-only; echo "---"; uv run pytest -q
---
195 passed in 5.41s
```

### 3.7 pre-commit

```
$ uv run pre-commit run --all-files
ruff check...............................................................Passed
ruff format..............................................................Passed
mypy.....................................................................Passed
fixture licenses (MT-D6).................................................Passed
```

## 4. Deviations

From `PLAN.md`: none in scope. Every Build item of the MT-M2 entry is present; nothing from MT-M3 or later was started.

From the worker plan (decided by Giorgos at plan approval):
1. **Θέμα Δ** = one `theme_4` item whose difficulty is not 1 (2, 3 or null), distinct from Γ. D1 says only "one theme_4 item". `TB1_EXAM` and the MT-M1 `SLOTS` table in `tests/test_fixtures.py` were updated to match. **Please record this on the D1 node.**
2. **Import rule (Q1):** the import updates content only for items that are `published` in the database. Items with another status are left untouched (no content change, no asset upload) and counted as `skipped (status: X)`. New items are inserted as `published`.
3. Partial unique index on `items.external_id` (addition 1), Hypothesis `ci` profile (addition 2), importer docstring on asset orphans (addition 3).

Found during verification on Giorgos's machine (worker fixes, not in the plan):

4. **Key-check bug in `download_prefix` (fix1).** The first run failed `test_download_prefix_rejects_unsafe_keys_before_writing[bank/a/./x]` with `DID NOT RAISE StorageError`. Cause: `PurePosixPath("a/./x").parts == ("a", "x")`, so the parser removed the `.` part before the check. The check now splits the raw key on `/`. The test was the control.
5. **SeaweedFS volume slots (fix1).** The first run failed two `PutObject` calls with `InternalError`. Evidence from Giorgos's machine: `dir/status` showed `"Max":8,"Free":0`, and the log said `No writable volumes and no free volumes left for {"collection":"test-…"}`. Each bucket is a collection that takes up to 7 volume slots on its first write. Compose now sets `-volume.max=100`. Volume files are sparse. Image tag unchanged.
6. **Test side effect (fix1).** `test_subject_comes_from_env` imported an item with a PNG through the CLI, which writes to the real `assets` bucket (volume 11 in the status output). It now imports an item without assets.
7. **Coverage source (fix2).** With `--cov=mt`, coverage matched `mt` as a package by module name. Alembic loads `env.py` and the version files under its own module names, so they showed 0% although they ran. Evidence: with `--cov=src/mt`, `v0001_items.py` went from 0% to 100% and `env.py` to 80%. CI and the README now use `--cov=src/mt`.
8. **Dependencies.** Runtime: `alembic`, `boto3`, `psycopg[binary]`, `sqlalchemy`. Dev: `boto3-stubs[s3]` (needed by mypy strict), `hypothesis`. `uv.lock` was regenerated on Giorgos's machine.
9. **Verify-file prediction.** For control 9c I predicted an SQLAlchemy identity error. The real failure is a database `UniqueViolation` on `pk_items` (plus an SQLAlchemy warning). The control holds either way.

## 5. Escalations and open questions

No escalation was needed. No frozen interface changed: MT-I1 and MT-I2 are untouched; MT-I5 was filled in as approved.

Open points for the Master:
1. **MT-I5 detail (Q5, approved by Giorgos).** Record it: one `ObjectStore` per bucket; `put(key, data, content_type=None)`, `get(key) -> bytes`, `exists(key) -> bool`, `presign_get(key, expires_s=3600) -> str`. `download_prefix`, `ensure_buckets` and `wait_ready` are functions outside the protocol.
2. **D1 node:** record the Θέμα Δ rule (deviation 1).
3. **Selector rules C1–C5** (approved): an item is eligible when it is `published`, **all** its chapters are in `chapters`, and none of its sections is excluded; a difficulty range excludes items without a difficulty; pins are placed first; slots are filled in spec order; `seed` must match `constraints.seed` when that is set. Worth a node, because MT-M4 and MT-M8 build on them.
4. **Known coverage gap:** `wait_ready` after a transient S3 error (`s3.py` line 113) has no test. Low risk; a stub-client test would close it.
5. **Pre-existing:** the dependency check still does not detect dynamic imports (MT-M1 open point 6).
6. **Dev buckets:** the CLI tests create the three real buckets (empty) on the developer's SeaweedFS. They write no objects there since fix1.
7. **Required status check** (from the MT-M1 report): please confirm that `ci` is now required in the `main rule` ruleset.

Worker effort was not timed. The work stayed inside the approved plan, with no sign of passing 1.5x the 12–16 h estimate. The two fix patches were small (11 and 2 changed lines in total).

## 6. Files changed

```
.agents/reports/MT-M2-report.md                   (this report)
.github/workflows/ci.yml                          (modified: HYPOTHESIS_PROFILE, --cov=src/mt)
README.md                                         (modified)
alembic.ini
infra/compose/compose.yaml                        (modified)
pyproject.toml                                    (modified)
uv.lock                                           (regenerated on Giorgos's machine)
src/mt/bank/__init__.py                           (modified: docstring)
src/mt/bank/db.py
src/mt/bank/importer.py
src/mt/bank/migrations/__init__.py
src/mt/bank/migrations/env.py
src/mt/bank/migrations/script.py.mako
src/mt/bank/migrations/versions/__init__.py
src/mt/bank/migrations/versions/v0001_items.py
src/mt/bank/models.py
src/mt/bank/repository.py
src/mt/cli/__init__.py                            (modified)
src/mt/domain/__init__.py                         (modified: exports)
src/mt/domain/exam.py
src/mt/selector/__init__.py                       (modified)
src/mt/selector/select.py
src/mt/storage/__init__.py
src/mt/storage/s3.py
tests/conftest.py                                 (modified)
tests/factories.py
tests/test_exam.py
tests/test_fixtures.py                            (modified: Θέμα Δ row)
tests/test_import_bank.py
tests/test_migrations.py
tests/test_repository.py
tests/test_selector.py
tests/test_selector_properties.py
tests/test_storage.py
```

`.agents/PLAN.md` and `.agents/graph.md` were not edited. No Τράπεζα Θεμάτων text was added.
