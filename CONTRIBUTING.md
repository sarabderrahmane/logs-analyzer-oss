# Contributing to logs-analyzer

Thanks for considering a contribution. This document covers code style,
commit conventions, and the PR process.

## Code style

### Backend (Python)

- Python **3.12+** only. Use modern types (`list[str]`, `dict[str, Any]`,
  `X | None`).
- Environment management via **uv**.
- Format with `uv run ruff format src tests`.
- Lint with `uv run ruff check --fix src tests`.
- Type-check with `uv run mypy --strict src` (currently best-effort, not
  CI-enforced).
- **Pydantic v2** for all data models. **SQLModel** is not used today, raw
  SQL is preferred.
- **FastAPI** : one router per domain (`api/audits.py`, `api/projects.py`).
- **structlog** exclusively. No `print()` in production code.
- **Async** by default for I/O ; sync only for pure CPU work.

### Frontend (TypeScript)

- TypeScript **strict** (`"strict": true` in `tsconfig.json`).
- React functional components, no classes.
- **Tailwind CSS** for styling.
- **TanStack Query** for server state ; no Redux.
- API client typed via `openapi-typescript` from the FastAPI OpenAPI schema.

## Tests

- Backend : `pytest` + `pytest-asyncio`.
- Each new endpoint or service has at least 3 tests : happy path, error
  case, edge case.
- Pre-merge requirement : `uv run pytest -q` green, `uv run ruff check src
  tests` clean.
- Sample HTML fixtures under `backend/tests/fixtures/`.
- Frontend : Playwright e2e under `frontend/e2e/` (when relevant).

## Commit conventions

We use Conventional Commits :

```
<type>(<scope>): <subject>

<body>

<footer>
```

Types we use : `feat`, `fix`, `chore`, `docs`, `refactor`, `test`, `perf`.

Scope examples :
- `feat(phase-4-backend): T-B-49 — multi-tenancy …`
- `fix(api): handle empty session in /timeline`
- `docs(readme): add comparison table`

We aim for **one logical change per commit**. PRs with 30 unrelated commits
will be rejected ; we'd rather see a few focused ones.

## Branching

- `main` is always deployable.
- Feature branches : `feat/<scope>-<slug>`, e.g. `feat/T-B-52-webhooks`.
- Fix branches : `fix/<slug>`.
- Open a PR against `main`. Squash-merge unless the history is intentional.

## Pull request checklist

Before opening a PR :

- [ ] Tests added / updated for the change
- [ ] `uv run pytest -q` green locally
- [ ] `uv run ruff check src tests` clean (auto-fix with `--fix`)
- [ ] No `print()`, no commented-out code, no TODO without an issue
- [ ] Doc updated if the public API changed (README, ARCHITECTURE, OpenAPI
      auto-generated descriptions)
- [ ] Pre-commit hooks pass (`pre-commit run --all-files`)

In the PR description :

- **What** changed (1-3 sentences)
- **Why** (link to roadmap T-B-XX or issue)
- **Test plan** (commands you ran, output)
- Screenshots if frontend

## What we do not want

- ❌ Direct Anthropic SDK calls. The audit-seo project uses Claude CLI ;
  logs-analyzer doesn't call any LLM today.
- ❌ Adding microservices. Stay monolithic.
- ❌ Reverting to single-tenant after T-B-49. Always go through projects.
- ❌ Importing the audit-seo module. The two projects are decoupled.
- ❌ Committing `.env` files or any credentials.
- ❌ Skipping pre-commit hooks (`--no-verify`).

## Reporting bugs

Open a GitHub issue with :

- Reproduction steps (curl / pytest / log file sample)
- Expected behavior vs actual
- Version (`/info` endpoint) + deployment mode (Docker, bare metal)
- Logs around the failure (sanitize PII first)

## Security

If you find a security issue, do not open a public issue. Email the
maintainers (see `pyproject.toml` for current contacts).

## License

By contributing you agree that your contributions are licensed under the
AGPL-3.0, the same license as the project. See [LICENSE](LICENSE).
