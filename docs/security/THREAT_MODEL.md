# Threat model (STRIDE, living document)

Update this file whenever a new trust boundary, data store or external integration is added.

## Assets
Tenant notices and their PII · `pii_maps` (encrypted originals) · credentials & tokens · tenant API keys · audit log integrity · answer correctness (legal-information harm).

## Trust boundaries
1. Browser → API (internet) 2. MCP client → MCP server → API 3. API/worker → Postgres/Redis 4. API/worker → LLM provider (local Ollama, or external API) 5. Uploaded PDF content → parser/OCR → LLM context.

## Threats and controls

| # | Threat | STRIDE | Control (where) | Test |
|---|---|---|---|---|
| T1 | Tenant A reads tenant B's notices | I | Service authz + Postgres RLS with FORCE, app role without BYPASSRLS (`db/rls.py`, migrations) | cross-tenant integration suite |
| T2 | Tenant writes into public law corpus | T | RLS `WITH CHECK` excludes NULL tenant; only `kaghaz_ingest` writes public rows | RLS tests |
| T3 | Prompt injection via uploaded notice | T/E | Delimiters, injection scanner + quarantine, code-enforced tool allowlist, approval for write tools | `tests/security/test_injection.py` (≥30) |
| T4 | PII leaks to LLM / logs / traces | I | Local masking before LLM; log redaction processor; masked Langfuse input | PII precision/recall eval, log tests |
| T5 | Credential stuffing / brute force | S | Argon2id, rate limits on login, lockout/backoff, generic errors | auth tests |
| T6 | Stolen refresh token reuse | S | Rotation + family reuse detection, HttpOnly SameSite=Strict cookie | auth tests |
| T7 | Malicious PDF (bomb, parser exploit) | D/E | Magic-byte check, size/page caps, worker isolation with mem/time limits, non-root read-only container | upload validation tests |
| T8 | Agent runaway cost / loops | D | Max 8 steps, per-request cost cap in code | agent tests |
| T9 | Hallucinated legal answer | — (harm) | Claim-level citation verification, refusal threshold, disclaimer | eval: faithfulness, refusal accuracy |
| T10 | Secret leakage via repo | I | `.env` gitignored, gitleaks pre-commit + CI | CI |
| T11 | Vulnerable dependency | E | Lockfiles, pip-audit, pnpm audit, Dependabot | CI |
| T12 | Audit log tampering | R | Append-only grants for `audit_log`, `tool_calls` | RLS/grant tests |
| T13 | SSRF via document URLs | I | No server-side fetch of user URLs; corpus download script uses a domain allowlist | review |
| T14 | XSS via model/document text in UI | T | No `dangerouslySetInnerHTML` (lint rule), strict CSP | lint + e2e |
