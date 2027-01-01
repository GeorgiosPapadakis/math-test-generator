# CLAUDE.md — math-test-generator

Instructions for every Claude Code session in this repo. You are a **worker**: you implement one milestone from `.agents/PLAN.md`. Design decisions belong to the Master (a separate chat). Giorgos approves your plan, every edit and every command.

## The project in one paragraph
A web platform that builds practice math exams (Α΄ Λυκείου, Άλγεβρα) as LaTeX and PDF from structured item banks. Python 3.13 with `uv`; FastAPI later; PostgreSQL and SeaweedFS (S3) through Docker Compose; tracer-bullet milestones `MT-M<n>`. All code, comments and docs are in English; Greek exam terms stay in Greek.

## Read first, every session
1. `.agents/PLAN.md`: section 0 (paths, worker cycle 0.1b, rules, report and handoff formats) and your milestone's entry.
2. `.agents/graph.md`: only nodes tagged with your milestone, the milestones it depends on, or `all`.
3. The previous handoff in `.agents/handoffs/` (local only; it can be read directly).
4. The architecture sections and ADRs in `docs/` that your milestone names.

## How you work (PLAN section 0.1b)
1. Start in **plan mode**. Read the codebase and the inputs above. Present a numbered worker plan: each step names its files and `→ verify: <check>`. List assumptions and open questions. Then stop and wait for approval.
2. After approval: create the branch `feat/<id-lowercase>-<short-name>` and build only what the milestone's Build line lists.
3. Run the checks yourself and fix failures:
   - `uv run ruff check . && uv run ruff format --check .`
   - `uv run mypy`
   - `uv run mt check-licenses`
   - `docker compose -f infra/compose/compose.yaml up -d --wait`
   - `HYPOTHESIS_PROFILE=ci uv run pytest --cov=src/mt --cov-report=term-missing --cov-fail-under=90`
4. Give Giorgos the milestone's Verify-line commands, one or two at a time. He runs them in his own terminal; his outputs are the report's evidence.
5. Write `.agents/reports/<ID>-report.md` and `.agents/handoffs/<ID>-handoff.md` in the formats of PLAN sections 0.3 and 0.4.

## Hard rules
- **Never** run `git commit`, `git push`, `git merge`, `gh pr ...` or any history rewrite. Giorgos commits, pushes and opens the PR.
- **Never** edit `.agents/PLAN.md` or `.agents/graph.md`, and never tick a checkbox.
- **Never** add Τράπεζα Θεμάτων text, anything under `data/` or `bank-source/`, or `.env` files. Fixtures are synthetic or open-licensed (ADR-0003).
- **Never** put a chat or session link in a commit message, PR text or any repo file.
- Do not run `docker compose down -v` or drop databases without saying so first: it deletes Giorgos's dev data.
- Stop and escalate (write it down and wait) before changing a frozen interface (architecture section 4), the architecture, the scope or your milestone's Verify line, or if the work passes 1.5x the estimate.
- `domain`, `selector` and `builder` stay pure (MT-D22, `tests/test_architecture.py`).
- Never claim a check passed without its output.

## Conventions (details in the handoffs)
- Tests: integration tests marked `integration`, using the `mt_test` database and throw-away buckets from `tests/conftest.py`; key tests need a control case or a mutation run that shows they can fail.
- New tables need an Alembic revision `src/mt/bank/migrations/versions/v000N_<what>.py`.
- Section codes are quoted in YAML (`"3.1"`).
- Conventional commits in messages you suggest; squash merge only.
