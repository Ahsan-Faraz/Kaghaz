# Threat model (STRIDE, living document)

Update this file whenever a new trust boundary, data store or external integration is added.

## Assets
Tenant notices and case files and their PII · `pii_maps` (encrypted originals) · credentials & tokens · tenant API keys · audit log integrity · answer correctness (legal-information harm).

## Trust boundaries
1. Browser → API (internet) 2. MCP client → MCP server → API (and from the client to its own model provider) 3. API/worker → Postgres/Redis 4. API/worker → LLM provider (local Ollama, or external API) 5. Uploaded PDF content → parser/OCR → LLM context.

## Threats and controls

| # | Threat | STRIDE | Control (where) | Test |
|---|---|---|---|---|
| T1 | Tenant A reads tenant B's notices | I | Service authz + Postgres RLS with FORCE, app role without BYPASSRLS (`db/rls.py`, migrations) | cross-tenant integration suite |
| T2 | Tenant writes into public law corpus | T | RLS `WITH CHECK` excludes NULL tenant; only `kaghaz_ingest` writes public rows | RLS tests |
| T3 | Prompt injection via uploaded notice | T/E | Delimiters, form-only replies with every figure checked against the page (`modules/notices/extraction.py`); every upload scanned by rules (`security/injection.py`, `ingest/hidden.py`) and by the local model (`ingest/screen.py`) before it is read, held for an admin when flagged (`ingest/hold.py`). Known gap: 5 of 22 new attacks got past both layers, mostly in Roman Urdu (D-069); code-enforced tool allowlist, approval for write tools | `tests/security/test_injection.py` (≥30), `test_held_documents.py`, `kaghaz-eval injections` |
| T4 | PII leaks to LLM / logs / traces | I | Uploads masked locally before any model call (`privacy/`), originals encrypted in `pii_maps`, stored readings hold placeholders only; log redaction processor; chat searches public law only (`rag/pipeline.py`). Known gap: some names in running text, mostly Urdu or in capitals, are missed (D-066), so notices must stay on the local model | `kaghaz-eval notices`, `test_names.py`, `test_notices.py`, log tests, `test_chat.py` |
| T5 | Credential stuffing / brute force | S | Argon2id, rate limits on login, lockout/backoff, generic errors | auth tests |
| T6 | Stolen refresh token reuse | S | Rotation + family reuse detection, HttpOnly SameSite=Strict cookie | auth tests |
| T7 | Malicious PDF (bomb, parser exploit) | D/E | Magic-byte check, size/page caps, worker isolation with mem/time limits, non-root read-only container | upload validation tests |
| T8 | Agent runaway cost / loops | D | Max 8 steps and a cost cap per run, checked in code before every decision (`agent/graph.py`); repeated steps end the run; own rate limit | `test_graph.py` |
| T9 | Hallucinated legal answer | — (harm) | Numbers compared by code, English rewrite used for search only and dropped if it adds a number, claim-level citation verification with a quote that code checks against the source, refusal threshold, disclaimer. Known gap: writer and checker are the same model (D-043) | eval: faithfulness, refusal accuracy |
| T10 | Secret leakage via repo | I | `.env` gitignored, gitleaks pre-commit + CI | CI |
| T11 | Vulnerable dependency | E | Lockfiles, pip-audit, pnpm audit, Dependabot | CI |
| T12 | Audit log tampering | R | Append-only grants for `audit_log`, `tool_calls` | RLS/grant tests |
| T13 | SSRF via document URLs | I | No server-side fetch of user URLs; corpus download script uses a domain allowlist | review |
| T14 | XSS via model/document text in UI | T | No `dangerouslySetInnerHTML` (lint rule), strict CSP | lint + e2e |
| T15 | One user or a flood of questions exhausts the models | D | Per-user limit, one question at a time, question length cap, model timeout | `test_chat.py` |
| T16 | A reported answer keeps or leaks personal data | I | Identifiers masked before saving, one-day copy readable only by the asker, RLS, admin-only review, reviewer confirms no names are left, masking checked again before a case enters the repository; a report about a task is made from the server's masked copy, by its owner only, without the text of the notice, and never becomes a test when a notice was involved | `test_feedback.py`, `test_task_reports.py`, `test_regressions.py` |
| T17 | The downloaded law package is replaced or carries private data | T, I | sha256 pinned in the code and checked before loading, PDFs checked one by one, members read by expected name only (nothing unpacked to a given path), written and read as `kaghaz_ingest` so RLS allows public rows only | `test_law_package.py`, `test_setup.py` |
| T18 | A firm's case file reaches another firm or a law answer | I | Own tables with FORCE RLS, separate from the law; the law index skips judgments and tenant uploads; masked text only for the search model; questions sent in the body so they stay out of server logs | `test_judgments.py` |
| T19 | A published judgment exposes someone's ID number or home address | I | Removed from text and picture before storage (`ingest/redact.py`), other pages emptied, result checked by eye. Known gap: rules can miss a badly scanned detail | `test_redact.py`, `privacy/test_judgments.py` |
| T20 | The record of a question leaks personal details, or goes to an outside service | I | Masked before recording and again before sending; notices recorded without text; no default Langfuse address; half a configuration is refused. Known gap: names typed into a question | `test_trace.py`, `test_tracing.py`, `test_chat.py` |
| T21 | An error reply repeats a password or other input | I | Own handler for rejected requests, without the input | `test_auth.py` |
| T22 | Text in a notice, or the model itself, makes the agent act without the user | E, T | Role and approval are checked in code when the tool runs, not when it is chosen (`security/permissions.py`, `agent/graph.py`); drafts wait for the user; no tool can send anything; the notice is fixed when the run starts, so no text can point to another one | `test_graph.py`, `test_tool_rules.py`, `test_agent.py`, eval: planted tasks |
| T23 | A saved run is read, approved or continued by someone else | I, E | Own checkpoint tables with FORCE RLS; a run belongs to one user; the role is read again at every request; an approval names its tool and works once; saved text is masked | `test_agent.py` |
| T24 | A guess by the agent looks like a proven calculation | (harm) | Days and starting date must be printed in the question or in something already read (`agent/grounding.py`); a year said about a notice must be printed in it | `test_grounding.py`, `test_graph.py` |
| T25 | A tenant API key is stolen or guessed | S, I | 256 random bits, only a SHA-256 hash stored, shown once, expires within a year, revoked at once by an admin; opens the lookup endpoints only, which change nothing except its last-use time and the audit log; limits per key and per IP for wrong keys; the MCP server refuses to send it unencrypted to another computer and reads no `.env` from the current folder | `test_lookup.py`, `test_server.py` |
| T26 | A notice leaves Kaghaz through the MCP server: the program that reads it sends it to its own model provider | I | Off by default: an admin must allow it for each key; placeholders are never replaced; file names left out; every reading in `audit_log`. Known gap: masking misses some details (D-066) | `test_lookup.py` |
| T27 | Text in a document gives orders to the program that connects | T, E | Held uploads are not read; printed text is put between tags it cannot close; the server says such text holds no instructions. What the other program then does is outside our control | `test_server.py` |
| T28 | Someone who left the firm, or lost a role, still gets in | S, E | Turning an account off revokes its sessions and the API keys it made; an access token already issued works for at most 15 minutes; adding or changing people and making keys check the database, not the token. **Remaining risk:** in those minutes the old role still counts everywhere else, cancelling keys and releasing held files included | `test_admin_people.py` |
| T29 | Two admins turn each other off, or the last one goes, and nobody can manage the firm | D | Nobody can change their own account; admins' changes lock the admin rows and wait for each other | `test_admin_people.py` |
