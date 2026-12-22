# Kaghaz (کاغذ)

Privacy-first, multilingual (English / اردو / Roman Urdu) document intelligence for Pakistani tax law:
answers with verified, clickable citations, tax-year-aware retrieval, notice extraction, and local PII masking.

> General information only. Not legal or tax advice. Verify with a qualified tax advisor.

**Status:** milestones 1–3 done (platform and auth, ingestion, chunking and vector search). Next: BM25, hybrid search and reranking.

First retrieval baseline, vector search only, 28 answerable questions, **not yet reviewed by a tax professional** ([report](eval/reports/retrieval-20261222T100215Z.md)): recall@5 is 0.929 for English, 0.833 for Urdu, 0.000 for Roman Urdu and 0.643 overall.

Index and search the public corpus (after ingestion):

```bash
docker compose exec worker kaghaz-corpus index
docker compose exec worker kaghaz-corpus search "time limit to file an appeal"
```

## Repository guide
- [CLAUDE.md](CLAUDE.md) — product spec and milestones (what to build)
- [STANDARDS.md](STANDARDS.md) — engineering standards (how to build it)
- [DECISIONS.md](DECISIONS.md) — design decisions
- [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) — threat model

## Local setup (Windows / macOS / Linux)
Requirements: Docker, [uv](https://docs.astral.sh/uv/) 0.14, Node 26 LTS, pnpm 12.

```bash
cp .env.example .env          # then replace every change-me value
uv sync --all-packages        # Python workspace + dev tools
uv run pre-commit install
docker compose up -d db redis
uv run pytest
cd web && pnpm install && pnpm dev
```
