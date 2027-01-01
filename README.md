# Math Test Generator

[![CI](https://github.com/GeorgiosPapadakis/math-test-generator/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/GeorgiosPapadakis/math-test-generator/actions/workflows/ci.yml)

A web platform that builds practice math exams for Greek lyceum teachers, as LaTeX and PDF, from structured exercise banks. First scope: Α΄ Λυκείου, Άλγεβρα.

> Status: in development. See `.agents/PLAN.md` for the current milestone.

## What it is for

Practice tests, διαγωνίσματα and ωριαία τετραμήνου. It does **not** produce the official end-of-year exam: there, Θέμα Β and Θέμα Δ are drawn by lottery from the Τράπεζα Θεμάτων on exam day.

## Bank data

This repository contains no Τράπεζα Θεμάτων text. A self-hoster imports their own copy with the `import-bank` command. Tests use exercises with open licenses. See `docs/adr/0003-bank-data-policy.md`.

## Documentation

- Scope: `docs/scope.md`
- Architecture: `docs/architecture.md`
- Decisions: `docs/adr/`
- Plan and knowledge graph (agent coordination): `.agents/`

## Development

Requires [uv](https://docs.astral.sh/uv/) and Docker with Compose.

```bash
uv sync                                                    # Python 3.13 and dependencies
uv run pre-commit install                                  # ruff, mypy, license check on commit
docker compose -f infra/compose/compose.yaml up -d --wait  # postgres, seaweedfs, LaTeX worker
uv run pytest                                              # tests (use their own database)
```

The first `up` builds the LaTeX worker image (`worker/`, minimal TeX Live 2025 with
XeLaTeX and Libertinus; about 5 minutes). After a change under `worker/`, rebuild with
`docker compose -f infra/compose/compose.yaml up -d --build --wait`.

The worker sits on an internal Docker network with no internet access (ADR-0001). In
development and CI, a small gateway publishes it on `127.0.0.1:8090` (`MT_WORKER_PORT`)
and forwards only `POST /compile` and `GET /healthz`. The `mt.render` client reads
`MT_WORKER_URL` (default `http://127.0.0.1:8090`). The integration tests also call the
`docker` CLI to check the worker's sandbox.

Load item folders into the local database:

```bash
uv run alembic upgrade head                 # create or update the tables
uv run mt import-bank fixtures/items        # or s3://bank-source/<prefix>
```

`import-bank` inserts new items as `published` and updates the content of items that are
already `published`. Items with any other status are skipped. Running it twice changes nothing.

Checks that CI runs: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`,
`uv run mt check-licenses`, and `uv run pytest --cov=src/mt --cov-fail-under=90`.

Usage and results sections arrive with the milestones that produce them.

## License

Source-available, all rights reserved. Use, copying or redistribution needs written permission. See `LICENSE`.
