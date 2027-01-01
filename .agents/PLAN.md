# PLAN — Math Test Generator (MT)

Status: approved by Giorgos on 2026-11-07. Stage 5 (implementation) is open.
Prefix: `MT`. Method: tracer bullets, one worker at a time, strictly linear.

## 0. Paths, worker cycle and rules

These paths override the folder instructions for this repo.

| What | Path |
|---|---|
| This plan | `.agents/PLAN.md` |
| Knowledge graph | `.agents/graph.md` |
| Worker reports | `.agents/reports/<ID>-report.md` |
| Worker handoffs | `.agents/handoffs/<ID>-handoff.md`: local only, git-ignored, never committed |
| Claude Code instructions | `CLAUDE.md` (repo root; loaded by every Claude Code session) |
| Scope (Stage 2) | `docs/scope.md` |
| Architecture (Stage 3) | `docs/architecture.md` |
| ADRs | `docs/adr/` |

ID note: `D<n>` in this plan and in `docs/` means the graph node `MT-D<n>`.

### 0.1 Worker cycle (MT-D25)

Workers are chats with a sandbox. They never push. Giorgos audits, tests, commits and opens the PR.

1. **Start (Giorgos).** From an up-to-date `main`, Giorgos runs `git archive --format=zip -o mt-<sha>.zip HEAD`. He opens a new worker chat and uploads the zip plus the previous worker's handoff file (not in the zip, because handoffs are git-ignored), then pastes the prompt written by the Master.
2. **Read (worker).** Unzip. Read the full file tree. Read every file in `src/`, `tests/`, `worker/`, `templates/`, `infra/` and `.agents/`. Skip lockfiles and fixture bodies. Then read the architecture sections, ADRs and graph nodes that the milestone names, plus the previous handoff file that Giorgos uploaded.
3. **Worker plan (worker), then STOP.** Write a numbered step plan: each step names the files it touches and its check (`<step> → verify: <check>`). List assumptions and open questions. Wait for Giorgos's approval. Do not write code before approval.
4. **Build (worker).** `git init` the unzipped tree and commit it as the baseline. Implement the approved plan, staying inside the milestone. Giorgos's machine executes the code: the worker may run quick checks in its sandbox, but the evidence always comes from Giorgos's machine and CI.
5. **Deliver (worker).**
   - `<ID>.patch`: `git diff --binary` against the baseline, applying cleanly to `main` at `<sha>`.
   - `<ID>-verify.md`: the exact commands Giorgos runs locally (setup, lint, types, tests, Compose), in order, with the expected result for each.
   - A short summary of the patch: files, purpose, anything risky to audit first.
6. **Audit and test (Giorgos).** Create the branch, run `git apply --check` then `git apply`, read the diff, run the verify commands, and paste the outputs back to the worker. If a check fails, the worker fixes it and sends a new patch.
7. **Report and handoff (worker).** With Giorgos's real outputs, the worker writes `.agents/reports/<ID>-report.md` (section 0.3, committed) and `<ID>-handoff.md` (section 0.4, local only), both delivered as files. Giorgos saves the handoff in `.agents/handoffs/`, which git ignores.
8. **PR (Giorgos).** Giorgos commits with conventional commits, adds the report (not the handoff), pushes the branch, and opens the PR. CI must be green. **Do not merge yet:** the merge happens in step 9, after the Master's verification.
9. **Verify (Master).** Giorgos brings the report, the handoff and the PR link to the Master chat. The Master checks the evidence against the milestone's Verify line, updates `PLAN.md` and `graph.md`, and writes the next handoff prompt. Giorgos adds the Master's two files to the same PR, then squash-merges it.

### 0.1b Worker cycle with Claude Code (MT-D33: the standard cycle from MT-M4; section 0.1 is the fallback)

The worker is a Claude Code session in VS Code, inside WSL, in the repo. It reads `CLAUDE.md` at start. Steps 1-7 replace steps 1-8 of section 0.1; step 9 of 0.1 (Master verification) is unchanged.

1. **Start (Giorgos).** `main` up to date. **A fresh Claude Code session per milestone** (never resume an idle one), permission mode `default`, **plan mode on**. Paste the Master's kickoff prompt. The previous handoff is read from `.agents/handoffs/` directly. After approval, the worker saves the approved plan to `.agents/handoffs/<ID>-plan.md` (git-ignored) and re-reads it after any compaction.
2. **Read and plan (worker), then STOP.** In plan mode: read the codebase and the milestone inputs, then present the worker plan (steps with `→ verify`), assumptions and open questions. Giorgos approves, edits, or first brings the plan to the Master.
3. **Build (worker).** Leave plan mode. Create the branch `feat/<id-lowercase>-<short-name>`. Every edit and every command needs Giorgos's approval in the panel. Run lint, types, tests and Compose on this machine, and fix failures in the same session.
4. **Verify-line run (Giorgos).** Giorgos runs the milestone's Verify-line commands himself in his own terminal. Those outputs are the evidence in the report.
5. **Report and handoff (worker).** The worker writes `.agents/reports/<ID>-report.md` (section 0.3) and `.agents/handoffs/<ID>-handoff.md` (section 0.4).
6. **Commit (Giorgos).** Giorgos reads `git diff`, then commits (conventional commits), pushes, and opens the PR with **"WAIT FOR MASTER"** in the description. The worker never commits, pushes or opens PRs.
7. **Verify and merge.** As step 9 of section 0.1: the Master verifies, Giorgos adds the Master's files to the same PR, then squash-merges.

### 0.2 Worker rules

1. Stay inside your milestone. Build backend first, then API and UI, with tests alongside.
2. Do not change a frozen interface (architecture section 4), the architecture, the scope, or your verification check. Stop and escalate instead.
3. If the work passes 1.5x the estimate, stop and escalate.
4. Never add Τράπεζα Θεμάτων text (ADR-0003).
5. Never edit `.agents/PLAN.md` or `.agents/graph.md`. Never tick a checkbox. Under `.agents/`, write only your report. The handoff is a separate file that is never committed.
6. Follow the `/coding` skill. Never claim a check passed unless its output is in the report.
7. Git conventions (MT-D24): branch `feat/<id-lowercase>-<short-name>`; conventional-commit messages; one PR per milestone; squash merge only.

### 0.3 Report (six sections)

1. Milestone ID
2. What was done, plus the approved worker plan as an appendix with each step marked done or changed
3. Verification evidence: every command from the milestone's Verify line with its real output from Giorgos's machine, plus the green CI run link
4. Deviations from `PLAN.md` and from the worker plan
5. Escalations and open questions
6. Files changed

### 0.4 Handoff (for the next worker; local only, never committed)

1. State of the repo after this milestone: what exists and what works.
2. How to run it locally: the minimal commands.
3. Interfaces and conventions the next worker must follow (names, folders, test patterns).
4. Known issues, workarounds and sandbox limits met.
5. What the next milestone should read first.

A milestone starts only after the previous one is ticked by the Master.

## 1. Current milestone

`MT-M4 — End-to-end generation slice` (active; starts when content task MT-C1 is done).

Repo: https://github.com/GeorgiosPapadakis/math-test-generator

## 2. Setup (Giorgos, before MT-M1)

- [x] MT-S1 — Create the public GitHub repo. Commit `docs/` (scope, architecture, ADRs) and `.agents/` (PLAN, graph). Turn on branch protection for `main` (pull request plus green CI required).
  Verify: the repo URL is sent to the Master; `main` rejects a direct push.

## 3. Milestones

Estimates are in hours. At 5-10 hours per week, one milestone takes about 1-3 weeks.

### TB-1 — Walking skeleton

- [x] **MT-M1 — Repo skeleton, domain and CI** (10-14 h) — **verified by the Master 2026-12-05** (PR #4, merged as `8af5b05`; report `.agents/reports/MT-M1-report.md`)
  Depends on: MT-S1. Architecture: sections 3, 4.1, 8, 9, 12.
  Build: `uv` project and the repo layout; `ruff`, `mypy` (strict on `src/`), `pytest`, `pre-commit`; GitHub Actions on every pull request; Compose file with `postgres` and `seaweedfs` for local and CI; `domain` models for Item schema v1 and `Constraints` v1 (JSON Schema file); item-folder loader and validator; `mt check-licenses` with its pre-commit hook; the module dependency check; synthetic fixtures (clearly fake, license `own`). Delivered: 28 fixtures, so each of Κεφ. 2 and 3 alone fills every slot (approved deviation).
  Verify: CI is green on a pull request. One CI test proves that a fixture with license `iep-terms` fails `check-licenses`. One test proves that `selector` cannot import an I/O module. `uv run pytest` passes locally with Compose up.

- [x] **MT-M2 — Bank persistence, import and selector** (12-16 h) — **verified by the Master 2026-12-13** (PR #6, branch commit `ba8d411`, merged as `4bdd87f`; report `.agents/reports/MT-M2-report.md`)
  Depends on: MT-M1. Architecture: sections 3, 4.1, 4.2, 5, 6.2.
  Build: SQLAlchemy models and Alembic migrations for `items` and `item_status_events`; `bank` repository; `storage` (`ObjectStore` over SeaweedFS); `mt import-bank` from a local path or an S3 prefix, idempotent, items loaded as `published`; `selector` implementing the exam template (D1), deterministic for a given seed, raising `UnfillableSlotError`.
  Verify: importing the fixtures twice gives the same row count. Property tests (Hypothesis) prove three things: the same seed gives the same selection; every selected item is `published` and inside the chosen chapters; an empty slot raises the named error.
  Notes from the MT-M1 gate: `storage` adds the SeaweedFS S3 credentials, the three buckets and an S3 readiness check (the MT-M1 healthcheck only tests the master port). The import uses `LoadedItem.asset_files` (key → local path) from `bank/folders.py` to upload assets (MT-D28). Single-chapter selections must work on the fixtures (Κεφ. 2 alone, Κεφ. 3 alone).

- [x] **MT-M3 — LaTeX worker and builder** (12-16 h) — **verified by the Master 2027-01-02** (PR #8; report `.agents/reports/MT-M3-report.md`)
  Depends on: MT-M2. Architecture: sections 4.3, 7; ADR-0001, ADR-0005.
  Build: `latex-worker` image (minimal TeX Live, XeLaTeX, Libertinus) and its sandbox exactly as in section 7; `POST /compile` per the Renderer contract; `builder` with the exam and key templates (D1, D11); `render` client; one fixture with a figure (D10).
  Verify: the golden test on a Greek-and-math stress document passes (extracted text and page count). The security tests prove that `\write18` and reading `/etc/passwd` fail. A test proves the worker has no internet access. The figure fixture compiles.

- [ ] **MT-M4 — End-to-end generation slice** (8-12 h)
  Depends on: MT-M3 and content task MT-C1. Architecture: sections 5, 6.1.
  Build: `generations` table; `archive`; the generation service (select, build, render, store); `POST /api/exams`; minimal UI: chapter picker, then the exam PDF and the key PDF.
  Verify: a CI integration test runs the full flow on the fixtures and checks the PDF text. Giorgos imports the private seed bank and generates one real exam locally; the report records the command and a screenshot.
  Notes from the MT-M3 gate: the flow is select → build → fetch_assets → compile (MT-M3 handoff). `ExamMeta.chapters` comes from the constraints. Error mapping in the API: `RenderError` `unavailable` → HTTP 503 (retryable); `timeout` → 503; `compile_error`, `bad_request` and `limit_exceeded` → HTTP 500 with the worker log stored on the failed generation record (a build bug or bad item content, never shown raw to the teacher); `UnfillableSlotError` and `InvalidPinError` → HTTP 422 naming the slot or pin. The app runs on the host in dev and reaches the worker through the gateway (`MT_WORKER_URL`). After TB-1 closes, tag `v0.1.0`.
  **Closes TB-1.**

### TB-2 — Persistent service, deployed

- [ ] **MT-M5 — Single-user auth, archive and observability** (10-14 h)
  Depends on: MT-M4. Architecture: sections 4.4, 10.
  Build: `AuthProvider` with `SingleUserAuth` (configured credentials, session cookie); every route requires login; archive page with past generations; JSON logs with request id; `/healthz`, `/metrics`; admin usage page (D12).
  Verify: tests prove that an anonymous request is rejected on every route except `/healthz`. The archive lists a generation after it is created. Log lines are valid JSON with a request id.

- [ ] **MT-G1 — Deployment rights gate (Master and Giorgos)**
  Depends on: MT-M5. Decide how the bank data may be used on a deployed server (ADR-0003). Publish the decision as a node.

- [ ] **MT-M6 — Hetzner deployment, CD and backups** (12-18 h)
  Depends on: MT-G1. Architecture: sections 2, 9; ADR-0004.
  Build: Terraform (`hcloud`) for the VM, firewall and DNS; decide where the Terraform state lives (escalate the choice); production Compose with `caddy`; image build and push to GHCR; deploy workflow through a protected environment; nightly backup of Postgres and buckets to an off-site target; `docs/runbook.md` with a restore procedure.
  Verify: a merge to `main` deploys without manual steps. The HTTPS site generates and archives an exam. The report shows one full restore into a fresh VM or local Compose. The monthly cost estimate is at or under €25. A test on the production Compose file proves it defines no `latex-gateway` and that `app` is the only other service on the `latex` network (MT-D34).
  **Closes TB-2.**

### TB-3 — Instruction parser (component A) and evals in CI (component E)

- [ ] **MT-M7 — LLM client, cost cap and eval harness** (10-14 h)
  Depends on: MT-M6. Architecture: sections 4.4, 5, 11; ADR-0002.
  Build: `LLMClient` with per-call logging to `llm_calls` and the monthly hard cap; a stub for tests; the eval harness (MLflow file store, JSON baselines in `evals/baselines/`, CI eval job with a regression gate); a rule-based baseline parser (keywords to `Constraints`).
  Verify: a test proves that a call over the cap is refused. The CI eval job runs the baseline on the dev split and fails when a metric drops below the committed baseline.

- [ ] **MT-M8 — Instruction parser and UI integration** (12-16 h)
  Depends on: MT-M7 and content task MT-C2. Architecture: sections 6.1, 11.
  Build: the LLM parser that returns schema-valid `Constraints`; the fallback to chapters only, with the error shown; the free-text field in the UI; model choice against the eval set (escalate the choice with numbers).
  Verify: the report shows parse accuracy on the 40-instruction held-out set for the LLM parser and for the baseline, the cost per call, and the latency. The CI gate passes. A malformed LLM response falls back without a server error (test).
  **Closes TB-3. MVP complete.**

### TB-4 — Keycloak

- [ ] **MT-M9 — Keycloak locally, roles and token validation** (10-16 h)
  Depends on: MT-M8. Architecture: section 4.4; ADR-0004.
  Build: Keycloak in Compose with its own database and role; realm, clients and roles as code (committed realm export, no secrets); `KeycloakAuth` (OIDC login, token validation); `admin` and `teacher` roles on routes.
  Verify: tests prove that a teacher cannot reach admin routes and that an expired or forged token is rejected. Swapping `SingleUserAuth` for `KeycloakAuth` changes no table.

- [ ] **MT-G2 — Colleague access gate (Master and Giorgos)**
  Depends on: MT-M9. Confirm the rights position for 2-3 colleagues (D12).

- [ ] **MT-M10 — Keycloak in production** (8-12 h)
  Depends on: MT-G2.
  Build: Keycloak on the VM behind `caddy`; Keycloak's database included in the backups; memory measured under load.
  Verify: a second user signs in as a teacher in production and cannot reach admin routes. The report shows peak VM memory. If it is above 85% of RAM, escalate.
  **Closes TB-4.**

### TB-5 — Admin form for typed items

- [ ] **MT-M11 — Draft, preview, verify, publish** (12-16 h)
  Depends on: MT-M10. Architecture: sections 5, 6.3.
  Build: admin forms for (a) Θέμα Α and Σωστό-Λάθος items and (b) bank items, with images; preview through the worker; status changes per D9; `corrections` table.
  Verify: Giorgos adds one real item through the UI and it appears in a generated exam. Tests cover every allowed and every forbidden status change.
  **Closes TB-5.**

### TB-6 — Auto-tagger (component D)

- [ ] **MT-M12 — Tagger model and evaluation** (10-16 h)
  Depends on: MT-M11 and content task MT-C3.
  Build: embeddings plus a classifier for sections and difficulty; a majority-class baseline; F1 and a confusion matrix logged to MLflow; the CI regression gate.
  Verify: the report shows F1 per class for the model and the baseline on the held-out split, and a short error analysis.

- [ ] **MT-M13 — Tag suggestions in the admin form** (6-10 h)
  Depends on: MT-M12.
  Build: suggested tags in the admin form; the admin's accepted or changed tags are stored as labels.
  Verify: a test proves that a suggestion never publishes an item without admin action.
  **Closes TB-6.**

### TB-7 — Ingestion agent (component B)

- [ ] **MT-M14 — OCR comparison** (12-16 h)
  Depends on: MT-M13 and content task MT-C4.
  Build: compare 2-3 OCR approaches (chosen with the Master at the start) on the 30-page set; metric: edit distance against the corrected LaTeX, plus compile rate.
  Verify: the report has a results table per approach and a recommendation. The Master records the choice as a decision node.

- [ ] **MT-M15 — Agent pipeline with traces** (14-20 h)
  Depends on: MT-M14.
  Build: PDF, OCR, LaTeX, compile, fix with bounded retries, all as a traced pipeline; a no-retry baseline; output lands as a `draft`.
  Verify: the report shows success rate per step and compile rate, with and without retries, on the held-out pages.

- [ ] **MT-M16 — Duplicates, auto-tag and the correction loop** (10-14 h)
  Depends on: MT-M15.
  Build: duplicate flagging; auto-tagging of drafts with the MT-M12 model; admin corrections turned into versioned dataset files; CI re-evaluation on the new version.
  Verify: one corrected item produces a new dataset version, and CI re-runs the eval on it. The report shows the admin correction time on 5 items.
  **Closes TB-7.**

### TB-8 — Verified solutions (component C)

- [ ] **MT-M17 — SymPy verifier** (10-14 h)
  Depends on: MT-M16 and content task MT-C5.
  Build: a final-answer checker with SymPy for the supported item types; a hand-checked set of correct and wrong answers.
  Verify: the report shows the pass rate and the false-accept rate on the hand-checked set.

- [ ] **MT-M18 — LLM solutions in the teacher key** (10-14 h)
  Depends on: MT-M17.
  Build: LLM-drafted solutions; only SymPy-verified solutions enter the key; the others show "no verified solution" (D11).
  Verify: a test proves that an unverified solution never appears in the key. The report shows the verification pass rate on the bank.
  **Closes TB-8.**

### TB-9 — Polish and publish (Stages 7 and 8)

- [ ] **MT-M19 — Docs, write-up, usage numbers** (10-14 h)
  Depends on: MT-M18.
  Build: README (purpose, setup, usage, results, why Hetzner); the technical write-up with results and ablations; usage numbers from D12; the timed baseline (3 exams by hand, 3 with the tool).
  Verify: the Stage 8 quality checklist passes. The Master drafts the CV bullet and the retro.
  **Closes TB-9.**

## 4. Content tasks (Giorgos, not workers)

| ID | Task | Needed before | Estimate |
|---|---|---|---|
| MT-C1 | Real seed: 4 proofs, 20 Σ-Λ, 6 "Θέμα 2", 4 "Θέμα 4" in item folders; the bank items stay private. Quote section codes in YAML (`"3.1"`): unquoted they parse as numbers and are rejected | MT-M4 | 6-8 h |
| MT-C2 | 100 instructions (60 own, 40 from colleagues), labeled, split 60/40 | MT-M8 | 4-5 h |
| MT-C3 | Difficulty labels for about 80 bank items | MT-M12 | 2-3 h |
| MT-C4 | 30 PDF pages with corrected LaTeX | MT-M14 | 4-6 h |
| MT-C5 | Hand-checked solution set | MT-M17 | 2-3 h |

Do each task in a week when its milestone is not running, so the weekly budget holds.

## 5. Totals

- Worker milestones (19): about 198-282 hours.
- Content tasks: about 18-25 hours.
- Release 1 in total: about 216-307 hours, so about 5-14 months at 5-10 hours per week.
- MVP (MT-M1 to MT-M8 plus MT-C1 and MT-C2): about 96-133 hours, so about 2-6 months.

## 6. Status notes

- 2026-11-07: Stages 2 and 3 confirmed. Stage 4 draft written.
- 2026-11-07: PLAN approved. `graph.md` created. Stage 5 open. Current: MT-S1 (Giorgos).
- 2026-11-08: MT-S1 verified by the Master. Evidence: a direct push to `main` was rejected with `GH013: Repository rule violations` (ruleset `main rule`, active, no bypass, PR required, force pushes blocked). Repo is public. Commits use the GitHub noreply email. MT-M1 is active.
- 2026-11-08: Worker cycle changed to chats with zip, worker plan, patch, local verification and handoff (MT-D25). Git flow: trunk-based, squash merge only (MT-D24). License: all rights reserved (MT-D23). Handoffs are local only and git-ignored.
- 2026-11-15: Project parked by Giorgos for Voice Split, before MT-M1 started.
- 2026-12-04: Project resumed; Voice Split parked. MT-M1 is active.
- 2026-12-05: **MT-M1 verified and ticked.** Evidence checked: report sections 3.1-3.7; the Master also ran the merged suite independently (117 passed) and repeated both control runs (each named test fails when its rule is broken). Decisions MT-D26 to MT-D28. Process note: PR #4 was merged before verification; the report and these files follow in a separate PR. MT-M2 is active.
- 2026-12-13: **MT-M2 verified and ticked.** Evidence: report sections 3.2-3.7 from Giorgos's machine (195 passed, coverage 99.43%, three mutation controls fail as expected) and the green `ci` check on PR #6. The Master re-ran the 136 pure tests independently and two extra mutation controls (published filter, Θέμα Δ rule); both failed as expected. Decisions MT-D29 to MT-D32. Process note: PR #6 was again merged before the Master's verification; the report placeholders (commit, CI link) and these files follow in a separate PR. MT-M3 is active.
- 2026-12-13: Squash-only merging and "Require linear history" turned on. **MT-D33**: MT-M3 runs as a Claude Code trial (section 0.1b, `CLAUDE.md`); keep or revert at the MT-M3 gate.
- 2027-01-02: **MT-M3 verified and ticked.** Evidence: report sections 3.1-3.5 (Verify line run by Giorgos: golden 7, security 15, sandbox 18, figure 2; full suite 313 passed, coverage 99.56%; three mutation controls fail for the right reason and pass after revert; green cold-build CI on PR #8, TeX Live from the Utah mirror). The Master reviewed the worker, bundle, gateway and Compose code and re-ran 45 pure tests independently. Decisions MT-D34 to MT-D37. **MT-D33 kept**: Claude Code is the standard worker cycle from MT-M4 (fresh session per milestone). Open: E3 (Θέμα Α with a ορισμός) waits for Giorgos's choice.
- 2026-11-08: Follow-up for Giorgos after MT-M1's first green CI run: add "Require status checks to pass" with the CI job to the `main rule` ruleset. **Due now** (CI has a green run).
