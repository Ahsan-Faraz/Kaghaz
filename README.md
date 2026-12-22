# Kaghaz (کاغذ)

Privacy-first, multilingual (English / اردو / Roman Urdu) document intelligence for Pakistani tax law:
answers with verified, clickable citations, tax-year-aware retrieval, notice extraction, and local PII masking.

> General information only. Not legal or tax advice. Verify with a qualified tax advisor.

**Status:** milestones 1–4 done (platform and auth, ingestion, chunking, hybrid search and reranking). Next: the right law for the right tax year.

Retrieval on 28 answerable questions, **not yet reviewed by a tax professional** ([report](eval/reports/retrieval-20261222T113415Z.md)):

| Strategy | recall@5 | recall@10 | MRR | nDCG@10 |
|---|---|---|---|---|
| Vector (BGE-M3) | 0.643 | 0.750 | 0.571 | 0.611 |
| BM25 | 0.429 | 0.536 | 0.281 | 0.337 |
| Hybrid (RRF) | 0.607 | 0.714 | 0.520 | 0.555 |
| Hybrid + reranker | **0.786** | **0.893** | **0.684** | **0.733** |

recall@5 of hybrid + reranker by language: English 0.929 (14 questions), Urdu 1.000 (6), Roman Urdu 0.375 (8). Reranking 50 passages takes a median of 38.6 s on a laptop CPU, which is too slow for live chat.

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
