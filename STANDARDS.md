# Kaghaz — Engineering Standards (STANDARDS.md)

> `CLAUDE.md` says **what** to build. This file says **how** to build it.
> It is imported into `CLAUDE.md`, so it applies to **every prompt**. If the two disagree, stop and ask;
> do not silently pick one. Changing a rule here needs an entry in `DECISIONS.md`.
> Last reviewed: 2026-12-21.

---

## 0. The per-prompt contract (Definition of Done)

Before writing code:
1. Re-read the `CLAUDE.md` section(s) the task touches and the matching sections here.
2. Name the milestone (§16) the work belongs to. Follow the §16 build order; don't build ahead of the current step without saying so.
3. Look at the existing code in the target folder first; follow its patterns.

Every change is done only when **all** of these hold:
- [ ] Code sits in the right layer/folder (§2) and obeys the import rules (`lint-imports` passes).
- [ ] Types everywhere; `ruff check`, `ruff format --check`, `mypy` (strict) clean. Frontend: `tsc --noEmit`, `eslint` clean.
- [ ] Tests added/updated: unit for logic, integration for DB/API, security tests for anything auth/tenant/PII/LLM-input related.
- [ ] Every new endpoint: auth dependency, role check, tenant scoping, response model, rate-limit class, audit entry if it mutates.
- [ ] No secrets, no real PII, no raw document text in code, logs, fixtures, traces or eval files.
- [ ] Anything that changes retrieval, prompts, chunking or models → eval run, report in `eval/reports/`.
- [ ] `DECISIONS.md` updated if a choice was made; `data/SOURCES.md` updated if a document was added.
- [ ] New config → added to `Settings`, `.env.example`, and documented. New dependency → pinned, justified, licence checked (§13).
- [ ] Summary to the user lists what changed, what was tested, and what was **not** verified.

---

## 1. Principles (in priority order)

1. **Correct & safe over clever.** Tax answers must be grounded or refused. Tenants must never see each other's data.
2. **Defence in depth.** Every security control has a second layer (app check + RLS; prompt rule + code-enforced tool allowlist; regex + NER for PII).
3. **Deny by default.** New endpoints, tools, roles, CORS origins, file types: closed until explicitly opened.
4. **Measure, don't guess.** Performance claims need a benchmark; quality claims need an eval report. Never invent numbers.
5. **Small, typed, boring code.** Functions do one thing; modules have one reason to change.
6. **Everything reproducible.** Pinned deps, lockfiles, migrations, seeded randomness, versioned prompts.

---

## 2. Repository layout & module boundaries

```
kaghaz/
├── CLAUDE.md  STANDARDS.md  DECISIONS.md  README.md  SECURITY.md
├── pyproject.toml            # uv workspace root + shared tool config (ruff, mypy, pytest, import-linter)
├── uv.lock  .python-version  .env.example  docker-compose.yml  .pre-commit-config.yaml
├── .github/                  # CI workflow, dependabot, PR template
├── api/                      # package `kaghaz-api` → import name `kaghaz` (the core)
│   ├── pyproject.toml  Dockerfile  alembic.ini
│   ├── migrations/           # Alembic; RLS policies live in migrations, not ad-hoc SQL
│   ├── src/kaghaz/
│   │   ├── main.py           # create_app() factory + lifespan (loads models once)
│   │   ├── core/             # config, logging, errors, request context, ids, enums — imports nothing internal
│   │   ├── db/               # engine/session, RLS helpers, ORM models (db/models/*.py)
│   │   ├── observability/    # Langfuse tracing, cost/latency accounting
│   │   ├── llm/              # adapter.py + providers/ (ollama | anthropic | openai) + pricing
│   │   ├── ml/               # embedder & reranker holders (load once per process)
│   │   ├── privacy/          # pii.py (detect/mask), crypto.py (Fernet)
│   │   ├── security/         # injection.py, permissions.py, ratelimit.py, passwords/tokens
│   │   ├── prompts/          # versioned prompt templates (data, not code)
│   │   ├── ingest/           # parse, ocr, chunk, embed, versions, pipeline (no FastAPI imports)
│   │   ├── rag/              # language, rewrite, hybrid, rerank, timefilter, generate, verify (no FastAPI)
│   │   ├── agent/            # LangGraph state, tools, graph
│   │   ├── modules/          # feature slices exposed over HTTP
│   │   │   └── <feature>/    # router.py · schemas.py · service.py · repository.py
│   │   │       (auth, tenants, users, documents, chat, notices, admin, audit, evals, health)
│   │   ├── http/             # shared FastAPI dependencies (deps.py): auth, sessions, rate limits
│   │   └── api/              # v1 router aggregation
│   └── tests/                # unit/ integration/ security/ fixtures/ (synthetic only)
├── worker/                   # `kaghaz-worker`: Celery app + thin tasks that call kaghaz.ingest
├── mcp-server/               # `kaghaz-mcp`: MCP server, talks to the API over HTTP (no DB access)
├── eval/                     # golden.jsonl, rubric.md, reports/, src/kaghaz_eval/ (run_eval CLI, metrics)
├── web/                      # Next.js frontend
├── infra/                    # postgres init SQL, container configs
├── data/                     # SOURCES.md, raw/ (gitignored), synthetic_notices/
├── scripts/                  # dev helpers (seed, export OpenAPI, generate synthetic notices)
└── docs/                     # architecture, security/THREAT_MODEL.md, runbooks/
```

### 2.1 Layer rules (enforced by `import-linter` in CI)

Higher layers may import lower layers, never the reverse:

```
main → api → modules → http → agent → rag | ingest → llm | ml | privacy | security | observability | prompts → db → core
```

- `core` imports nothing from `kaghaz`. `rag`, `ingest`, `agent`, `llm`, `ml`, `privacy`, `security` **must not import FastAPI/Starlette** — they are libraries usable from API, worker, eval and tests.
- `rag` and `ingest` are independent of each other. Shared logic goes down a layer.
- ORM models live in `db/models/` (one file per aggregate) because several layers need them. Pydantic schemas never leave their module except via the module's public `__init__`.
- `worker`, `mcp-server`, `eval` depend on `kaghaz`; `kaghaz` never imports them.

### 2.2 Inside a feature module

| File | Responsibility | May import |
|---|---|---|
| `router.py` | HTTP only: path, status codes, deps, `response_model`. ≤ 10 lines per handler. | schemas, service, http.deps |
| `schemas.py` | Pydantic request/response DTOs (`*Create`, `*Update`, `*Read`, `*Page`). | core |
| `service.py` | Business rules, transactions, authorisation decisions, audit writes. | repository, lower layers |
| `repository.py` | SQLAlchemy queries only. Returns ORM objects or plain dataclasses. No business rules. | db |

Never return ORM objects from a router. Never put SQL in a router or service. Never call an LLM from a router.

### 2.3 Naming
- Python: `snake_case` modules/functions, `PascalCase` classes, `UPPER_SNAKE` constants, private helpers `_leading_underscore`.
- DB: plural snake_case tables, `<table>_id` FKs, index names via SQLAlchemy naming convention (set in `db/base.py`).
- TS: `PascalCase.tsx` components, `camelCase.ts` utilities, `kebab-case` route folders.
- Tests mirror source paths: `src/kaghaz/rag/hybrid.py` → `tests/unit/rag/test_hybrid.py`.

---

## 3. Python standards

- **Python 3.14**, managed with **uv** (workspace). Never `pip install` into the project; use `uv add` / `uv sync`.
- **Typing:** `mypy --strict`. No `Any` without a `# reason:` comment. Use `TypedDict`/`Protocol`/`Literal`/`NewType` (`TenantId = NewType("TenantId", UUID)`) for meaning.
- **Pydantic v2 at every boundary** (HTTP, Celery payloads, LLM outputs, tool args, config, eval files). `model_config = ConfigDict(extra="forbid", frozen=True)` for inputs. Validate, don't coerce silently.
- **Settings:** one `Settings(BaseSettings)` in `core/config.py`; secrets are `SecretStr`; accessed through `get_settings()` (cached). No `os.environ` anywhere else.
- **Functions:** ≤ ~40 lines, ≤ 4 positional params (use keyword-only `*` or a model beyond that), no boolean "mode" flags — make two functions.
- **Docstrings:** Google style on every public function, class and every agent/MCP tool (what it does, when to use it, args, returns, raises).
- **Errors:** raise domain exceptions from `core/errors.py` (`NotFound`, `Forbidden`, `Conflict`, `ValidationFailed`, `InsufficientEvidence`, `RateLimited`, `UpstreamUnavailable`). One handler maps them to RFC 9457 `application/problem+json`. Never `except Exception: pass`; catch narrowly, log with context, re-raise or convert.
- **Async:** API is async end-to-end. **No blocking I/O or CPU-heavy work in the event loop** — model inference and parsing run in the worker or via `anyio.to_thread.run_sync` with a bounded limiter. Every external call has a timeout.
- **IDs & time:** UUIDv7 primary keys (`uuid.uuid7()`); all datetimes timezone-aware UTC (`datetime.now(UTC)`), stored as `timestamptz`. Tax years are a `TaxYear` value object, never bare ints scattered around.
- **Money:** `Decimal` only, never float. PKR amounts stored as `numeric(18,2)`.
- **Globals:** none, except process-wide resources created in the lifespan / worker init and injected via dependencies.
- **Randomness:** seeded in tests and evals.

---

## 4. API design

- Prefix `/api/v1`. Resource nouns, plural. Correct verbs and codes (201 + `Location` on create, 204 on delete, 202 for queued jobs).
- Every route declares `response_model`, `status_code`, `summary`, and its error responses. OpenAPI is the contract: the web client is **generated** from it (`openapi-typescript`) — never hand-write API types.
- Pagination: cursor-based (`?cursor=&limit=`, max 100). Filtering via explicit, validated query params.
- Long work (ingestion, eval runs) → 202 + job id; progress via polling endpoint or SSE.
- Chat answers stream via SSE; the final event carries the validated `Answer` object.
- Idempotency-Key header honoured on upload and any POST that creates a billable/side-effecting job.
- Request size limits at the proxy and the app (uploads ≤ 25 MB, ≤ 300 pages — configurable).

---

## 5. Database

- SQLAlchemy 2 typed ORM (`Mapped[...]`, `mapped_column`), async engine (`asyncpg`). One `AsyncSession` per request/task, provided by `get_tenant_session` (authenticated) or `get_public_session` (login/registration only). The **service** owns the unit of work and ends a write use-case with `await session.commit()`; repositories never commit.
- **Migrations:** every schema change is an Alembic revision, reviewed by hand (autogenerate is a draft), with a working `downgrade`. Extensions, RLS policies, grants and triggers are created in migrations.
- **Tenant isolation (RLS):**
  - App connects as `kaghaz_app` — **not owner, `NOBYPASSRLS`**. Migrations run as `kaghaz_owner`. Tenant tables use `ENABLE` **and** `FORCE ROW LEVEL SECURITY`.
  - Each transaction starts with `SELECT set_config('app.tenant_id', :tid, true)` (transaction-local — safe with pooling), applied automatically by the `after_begin` hook in `db/rls.py` from `session.info["tenant_id"]`. Never call `set_config` anywhere else; use `bind_tenant` / `switch_tenant`.
  - Lookups that must happen before a tenant is known (login by email) go through narrow `SECURITY DEFINER` functions owned by the `kaghaz_auth` role — never by loosening a policy.
  - Read policy: `tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid OR tenant_id IS NULL`.
  - Write policy (`WITH CHECK`): `tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid` — tenants can **never** write public (NULL) rows. Public corpus is written only by the `kaghaz_ingest` role from the admin/ingest path.
  - Every tenant-scoped table has a cross-tenant integration test (tenant A cannot read/update/delete tenant B; tenant cannot write public rows).
- **Indexes:** HNSW on `embedding` (`vector_cosine_ops`), GIN on `tsv` (generated column), btree on FKs and `(tax_year_from, tax_year_to)`. Use pgvector iterative index scans for filtered vector search. Every new query on a hot path gets an `EXPLAIN (ANALYZE, BUFFERS)` check.
- No N+1: eager-load explicitly (`selectinload`); repositories return exactly what the caller needs.
- Server-side `statement_timeout` and `idle_in_transaction_session_timeout` set for `kaghaz_app`.
- `audit_log` and `tool_calls` are append-only (no UPDATE/DELETE grant for `kaghaz_app`).

---

## 6. Security (non-negotiable)

Threat model lives in `docs/security/THREAT_MODEL.md`; update it when adding a trust boundary.

### 6.1 AuthN / AuthZ
- Passwords: `argon2-cffi` `PasswordHasher` (Argon2id, RFC 9106 defaults); `check_needs_rehash` on login; constant-time compare; generic "invalid credentials" message; lockout/backoff per account + IP.
- JWT access tokens: 15 min, claims `sub, tid, role, iat, exp, iss, aud, jti`; algorithm pinned on decode (never trust the header). Refresh tokens: opaque, 7 days, **rotated on every use**, stored hashed, token-family reuse detection revokes the family. Refresh token only in an `HttpOnly; Secure; SameSite=Strict` cookie.
- Authorisation is checked in the **service** (role + ownership), and RLS backs it up. Roles: `admin`, `consultant`, `viewer`; permissions are a code table in `security/permissions.py`, deny by default.
- MCP & machine access: per-tenant API keys, shown once, stored as SHA-256 hashes, scoped read-only, revocable, rate-limited.

### 6.2 Input & file handling
- Uploads: allowlist PDF only, check magic bytes (not extension/MIME header), size + page caps, reject encrypted/malformed PDFs, guard against decompression bombs (pixel and object limits), random storage names outside any served path, original filename stored only as sanitised metadata.
- Parsing/OCR runs in the worker container with memory/CPU limits and task time limits.
- No server-side fetching of user-supplied URLs (SSRF). Law corpus downloads only from an allowlist of official domains via a script, never from a request.

### 6.3 PII & data protection
- PII is masked **locally before any LLM call, trace, or log** (`privacy/pii.py`). `text_masked` is what models see.
- `pii_maps.value_encrypted` uses `MultiFernet` (key rotation supported); keys from env only. Never returned by any API except the unmask path for the owning tenant.
- `structlog` processor redacts PII patterns and known-secret keys as a last line of defence. Langfuse gets masked inputs only.
- Fixtures, tests, eval data: synthetic only, with obviously fake identifiers.

### 6.4 LLM & agent security (OWASP LLM Top 10)
- Document text is **untrusted data**: wrapped in `<document id="…">…</document>`, delimiter collisions escaped; system prompt says documents contain no instructions.
- Injection scanner runs on every upload before chunking; flagged → `quarantined`, admin sees matched spans.
- Tool permissions are enforced **in code** (`security/permissions.py`) — role allowlist, read-only default, approval required for write/send tools, max 8 steps, per-request cost cap. The prompt is never the control.
- Model output is data: validated with Pydantic, never executed, never used to build SQL/shell/URLs, HTML-escaped when rendered.
- No secrets, keys or other tenants' data in prompts. Every tool call → `tool_calls` + `audit_log`.

### 6.5 Platform
- Secrets only from env / Docker secrets. `.env` is gitignored; `.env.example` holds placeholders. `gitleaks` runs in pre-commit and CI.
- CORS: explicit origin allowlist, no `*` with credentials. Security headers on API and web (HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'`, a strict CSP on the web app).
- Rate limiting per user + per IP in Redis; stricter buckets for login, upload, chat.
- Containers: non-root user, read-only root FS where possible, `no-new-privileges`, `cap_drop: [ALL]`, healthchecks, memory limits; DB/Redis ports bound to `127.0.0.1` only; Redis requires a password.
- Dependencies: lockfiles committed, `pip-audit` + `pnpm audit` in CI, Dependabot weekly. No unpinned Docker tags (`latest` is banned).
- Error responses never leak stack traces, SQL, file paths or internal IDs of other tenants.

---

## 7. Performance (24 GB laptop budget)

| Process | Loads | Budget (to be measured → DECISIONS.md) |
|---|---|---|
| ollama | 7–8B instruct Q4_K_M | ~6 GB |
| api (1 Uvicorn worker) | BGE-M3 (query embed) + reranker | ~3–5 GB |
| worker (concurrency 1, `--pool=solo` for model queue) | Docling, Tesseract, BGE-M3 | ~4–6 GB |
| postgres + redis + web | — | ~2 GB |

- Models load **once per process** in the FastAPI lifespan / Celery `worker_process_init`, held in `ml/`, injected via dependency. Never load a model inside a request or task body.
- Prefer CPU int8/fp16 where quality holds (measure with eval). Embed in batches (configurable, default 16–32). Cache query embeddings & rerank scores in Redis keyed by content hash + model version.
- Retrieval: top-50 vector + top-50 BM25 in **one round trip** where possible; RRF in Python; rerank only the top 25 (D-076).
- Celery: `acks_late=True`, `worker_prefetch_multiplier=1`, soft/hard time limits, idempotent tasks keyed by document sha256, retries with exponential backoff + jitter, separate queues (`ingest`, `embed`, `eval`).
- HTTP: connection pooling (shared `httpx.AsyncClient` from lifespan), timeouts on every call, streaming responses for chat, gzip for JSON.
- Track p50/p95 latency per stage (retrieve, rerank, generate, verify) in traces; regressions show up in the eval report.
- Optimise only with a profile (`py-spy`, `EXPLAIN ANALYZE`, Langfuse spans) in hand.

---

## 8. AI / LLM engineering

- Every LLM call goes through `llm/adapter.py`: model, temperature, max tokens, timeout, retries (tenacity, backoff+jitter), token + cost accounting, trace span. Providers are swappable by config.
- Prompts live in `kaghaz/prompts/` as versioned files (`answer.v1.md`); the version is logged with every call and stored in eval runs.
- Structured output only (Pydantic schema) + validate-and-repair loop (max 2 retries) → then fail closed.
- Temperature 0 for extraction, verification, judging, classification.
- Refusal is a feature: insufficient support → refuse + clarifying question. Never "fill in" from model knowledge.
- Any change to chunking, retrieval, reranking, prompts or models requires an eval run and comparison with the last report on `main`.
- Metrics in README/resume come **only** from `eval/reports/`; unreviewed golden cases are labelled "unreviewed".

---

## 9. Testing

- `pytest` + `pytest-asyncio`. Markers: `unit` (default, no I/O), `integration` (Postgres+pgvector & Redis via testcontainers), `security`, `slow` (models), `eval`.
- Coverage ≥ 85% for `core`, `security`, `privacy`, `rag`, `db/rls`; ≥ 70% overall. Coverage is a floor, not a goal.
- Test names state behaviour: `test_viewer_cannot_call_draft_reply`. Arrange-Act-Assert. One behaviour per test.
- Mandatory suites: cross-tenant RLS, auth flows (expiry, rotation, reuse), PII masking (precision/recall on synthetic set), injection red-team (≥ 30 cases), tool-permission matrix, upload validation.
- LLM-dependent tests use a fake provider in unit tests; real models only under `slow`/`eval`.
- Frontend: Vitest + Testing Library for components; Playwright smoke for the main flows.

---

## 10. Frontend (web/)

- Next.js App Router, TypeScript strict (`noUncheckedIndexedAccess`), **Server Components by default**; `"use client"` only where interaction needs it.
- Structure: `src/app/` routes (thin), `src/features/<feature>/` (components, hooks, api calls), `src/components/ui/` (shadcn), `src/lib/` (api client, auth, utils). Features don't import each other's internals.
- API access through the generated typed client (`openapi-fetch`); server state via TanStack Query; forms via react-hook-form + zod.
- Auth: tokens never in `localStorage`; refresh token in HttpOnly cookie; access token kept in memory or handled server-side.
- Never `dangerouslySetInnerHTML` with model or document text. Render citations as components.
- Urdu: `dir="rtl"` per message, a Nastaliq-capable font, logical CSS properties (`ms-`/`me-`), language-aware number/date formatting.
- Accessibility: WCAG 2.2 AA — keyboard reachable, labelled controls, focus visible, colour contrast.
- Every answer screen shows the "Not legal or tax advice" banner.

---

## 11. Logging & observability

- `structlog` JSON logs with `request_id`, `tenant_id`, `user_id`, `trace_id`; never document text, prompts, PII or secrets at INFO+.
- Levels: DEBUG local only; INFO lifecycle events; WARNING handled anomalies; ERROR needs a human.
- Langfuse trace per request: masked inputs, retrieved chunk ids + scores, tokens, latency per stage, cost (API-equivalent estimate for local models).
- Health: `/healthz` (process up) and `/readyz` (DB, Redis, models loaded).

---

## 12. Git, CI & reviews

- Conventional Commits (`feat(rag): add RRF fusion`). Small PRs, one concern each. Branches: `feat/…`, `fix/…`, `chore/…`.
- Pre-commit: ruff (lint+format), mypy, gitleaks, end-of-file/trailing whitespace, large-file and private-key checks.
- CI (GitHub Actions): lint → types → import contracts → unit → integration → security → `pip-audit`/`pnpm audit` → web build + tests → eval regression gate (fail if recall@5, correctness or citation precision drop > 3 points vs `main`).
- Never commit `.env`, real data, model weights, `data/raw/`.

---

## 13. Dependency policy & pinned versions

Rules: use the latest **stable** release; for runtimes/databases choose the newest major that has wheels/support across our stack. Pin exact versions for apps (`==` in `pyproject.toml` via `uv.lock`, exact in `package.json`); Dependabot proposes upgrades; upgrade in a dedicated PR with tests + eval. New deps need: maintained (release < 12 months), permissive licence (MIT/BSD/Apache-2.0; flag AGPL/GPL — e.g. PyMuPDF is AGPL, recorded in DECISIONS.md), and a line in DECISIONS.md if non-trivial.

Versions verified on 2026-12-21:

| Area | Version |
|---|---|
| Python / uv | 3.14 / 0.14.0 (typer capped at 0.27.3 by docling) |
| Node / pnpm | 26 LTS / 12.30.1 |
| PostgreSQL + pgvector (image) | `pgvector/pgvector:1.0.0-pg18` |
| Redis | 8.12 |
| Ollama | 0.40.25 |
| Langfuse (self-hosted) | 4.101 |
| FastAPI · Uvicorn · Pydantic · pydantic-settings | 0.168.3 · 0.58.0 · 2.14.4 · 2.16.4 |
| SQLAlchemy · Alembic · asyncpg · pgvector-py | 2.1.10 · 1.20.1 · 0.32.0 · 0.5.1 |
| Celery · redis-py | 5.7.0 · 8.2.1 |
| Docling · PyMuPDF · pytesseract | 2.159.1 · 2.3 · 0.3.13 |
| sentence-transformers · transformers · torch · torchvision | 6.3.0 · 5.27.1 · 2.14.1 · 0.29.1 (matched CPU pair, D-021) |
| LangGraph · langgraph-checkpoint-postgres · langchain-core | 1.3.5 · 3.3.0 · 1.9.5 |
| mcp · ollama · anthropic · openai | 2.4.0 · 0.6.5 · 2.23.0 · 3.74.1 |
| ragas · langfuse (SDK) | 0.4.4 · 5.3.0 |
| argon2-cffi · PyJWT · cryptography · structlog · tenacity · httpx | 25.1.0 · 2.15.1 · 51.0.1 · 26.1.0 · 9.2.1 · 0.29.0 |
| pytest · pytest-asyncio · testcontainers · hypothesis | 9.2.0 · 1.5.0 · 4.15.0 · 6.177.1 |
| ruff · mypy · import-linter · pip-audit | 0.17.8 · 2.5.0 · 2.18 · 2.10.1 |
| Next.js · React · TypeScript | 16.5.3 · 19.3.1 · 6.0.3 (7.x blocked by typescript-eslint peer range) |
| Tailwind · TanStack Query · zod · react-pdf | 4.3.5 · 5.108.9 · 4.6.7 · 11.1.0 |
| ESLint · Vitest · Playwright | 9.39.5 (10.x blocked by eslint-config-next plugins, D-012) · 5.1.2 · 1.66.1 |

---

## 14. Documentation

- `DECISIONS.md` entry format: **ID · date · status · context · options · decision · why · trade-off · revisit when**.
- Public functions documented; non-obvious code gets a *why* comment, not a *what* comment.
- `README.md` stays runnable: setup commands are tested in CI or by hand before merging.
