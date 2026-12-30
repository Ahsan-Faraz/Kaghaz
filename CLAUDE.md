# Kaghaz AI — Build Spec (CLAUDE.md)

> Read this whole file before writing any code. It is the single source of truth.
> Owner: Ahsan Faraz (GitHub: Ahsan-Faraz). Purpose: a production-grade portfolio project for AI Engineer roles.
> Build EVERYTHING in this spec. Nothing is optional. Follow the build order in §16 (milestone numbers are ids, not the order).
> **How** to build it (folder rules, security, performance, testing, pinned versions, per-prompt checklist) is in STANDARDS.md, imported below. Follow it on every prompt.

@STANDARDS.md

---

## 1. One-line pitch

**Kaghaz** (کاغذ, "paper") is a privacy-first, multilingual document-intelligence platform for Pakistani tax documents: it answers questions about tax law, SROs and FBR notices **with verified, clickable citations**, knows **which version of the law applies to which tax year**, extracts structured data from notices, masks personal data before any model sees it, and measures its own quality with an evaluation suite.

**Not legal advice.** Every answer screen shows: "General information only. Not legal or tax advice. Verify with a qualified tax advisor." The system must **refuse** when evidence is insufficient.

---

## 2. Users & core jobs

| User | Job to be done |
|---|---|
| Freelancer / small business | "I got an FBR notice — what does it mean, what's the deadline, what do I do?" |
| Accountant / tax consultant (tenant) | Upload clients' notices, search the law with citations, draft replies |
| Anyone | Ask in English, Urdu (اردو) or Roman Urdu: "freelancers ka tax rate 2023 mein kya tha?" |

---

## 3. Feature list (all required)

1. **Document ingestion** — PDFs (digital + scanned). OCR, layout-aware parsing, page + bounding boxes kept for every text span.
2. **Structure-aware chunking** — split by legal structure (Part → Section → Subsection → Clause / SRO paragraph), never mid-clause; fall back to token windows with overlap for unstructured docs.
3. **Time-aware RAG** — every chunk carries `effective_from`, `effective_to`, `tax_year_from`, `tax_year_to`, `source_version`, `amended_by`. Queries mentioning a tax year/date retrieve only the version in force; answers state which version was used and flag later amendments.
4. **Hybrid search** — BM25 keyword (exact section numbers, SRO numbers, terms like "withholding") + dense vectors, fused with Reciprocal Rank Fusion (RRF).
5. **Re-ranking** — cross-encoder re-ranks the top 25 (D-076) → keep top 5–8.
6. **Grounded answers with citations** — every sentence that states a fact carries `[n]` citations to chunk ids.
7. **Citation verification** — a separate verifier checks each claim against its cited passage (supported / partially / not supported). Unsupported claims are removed or the answer is downgraded; if too little is supported → "insufficient evidence" + clarifying question.
8. **Visual citations** — clicking `[n]` opens the original PDF page with the exact passage highlighted (bounding boxes).
9. **Multilingual** — questions in English / Urdu script / Roman Urdu. Roman Urdu normalisation + query rewriting into English and Urdu before retrieval; answer in the user's language.
10. **Notice understanding** — upload an FBR notice → structured JSON: notice type, section invoked, tax year, deadline, amount, required action, documents requested, risk level; plain-language explanation; draft reply (always marked "draft — review before sending").
11. **Privacy-first PII masking** — detect & mask CNIC, NTN, STRN, phone, email, IBAN, addresses, names **locally, before any LLM call**; reversible mapping kept server-side only; logs never contain raw PII.
12. **Multi-tenancy** — organisations (tenants) with users; each tenant sees only its own uploaded notices; Postgres Row-Level Security enforces it. Public law corpus is shared read-only.
13. **Secure agent** — LangGraph agent with tools (search_law, get_section, compare_versions, extract_notice, draft_reply, calculate_deadline). Tool permissions enforced in code (not by the prompt): per-role allowlist, read-only by default, human approval for anything that writes or sends, max steps + cost cap.
14. **Prompt-injection defence** — uploaded documents are untrusted data: wrapped in delimiters, never treated as instructions; a scanner flags instruction-like text in uploads (English + Roman Urdu patterns); flagged docs are quarantined for review.
15. **MCP server** — expose `search_law`, `get_section`, `explain_notice` as MCP tools so Claude/other clients can use Kaghaz.
16. **Evaluation suite + dashboard** — golden set, retrieval + generation + citation + refusal metrics, strategy comparisons, regression gate in CI.
17. **Observability** — every request traced (Langfuse self-hosted): prompts, retrieved chunks, scores, tokens, latency, cost.
18. **Background jobs** — ingestion/OCR/embedding run in Celery workers with progress status.
19. **Production frontend** — Next.js app: chat with citations, PDF viewer with highlights, notice upload + extracted card, documents library, eval dashboard, admin (tenants, users, audit log).
20. **Every mistake becomes a test** — a "Wrong answer" button saves the masked question, the retrieved passages and the answer; Kaghaz suggests which stage failed (source data, search, tax year, or writing); a human confirms the cause and the correct answer; the case joins a permanent regression set that CI runs on every change (§15).
21. **Ask before answering** — when the answer depends on facts the user has not given (for a salary: medical allowance, medical cover from the employer), Kaghaz asks for them first, one short question at a time, and says which fact changed the answer. Starts with salary questions.
22. **Judgment library** — search past court and tribunal judgments by section, topic or court, with the same citations and page highlights. Published judgments are shared; each firm's own case files stay private to it (RLS, PII masking and the injection scan come first).

**Headline features** (finish these before anything else): right law for the right tax year (3), proof on the original PDF page (8), every mistake becomes a test (20).

---

## 4. Architecture

```mermaid
flowchart TD
    A[PDFs & scanned notices] --> B[OCR + layout parsing]
    B --> C[PII detection & masking]
    C --> D[Structure-aware chunking + legal metadata]
    D --> E[(PostgreSQL + pgvector + full-text)]
    F[User question EN/UR/Roman Urdu] --> G[Language detect + normalise + query rewrite]
    G --> H[Hybrid search BM25 + vector + RRF]
    E --> H
    H --> I[Cross-encoder re-rank]
    I --> J[Version / tax-year filter]
    J --> K[LangGraph agent + permissioned tools]
    K --> L[Answer generation with citations]
    L --> M[Citation verifier]
    M --> N{Enough support?}
    N -->|Yes| O[Answer + visual citations]
    N -->|No| P[Refuse / ask clarification]
    O --> Q[Eval + Langfuse tracing]
    P --> Q
```

---

## 5. Tech stack (fixed)

| Layer | Choice |
|---|---|
| Frontend | Next.js (App Router) + TypeScript + Tailwind + shadcn/ui; PDF.js (react-pdf) for highlighted citations |
| Backend | Python 3.14, FastAPI, Pydantic v2, uv (DECISIONS.md D-001) |
| DB | PostgreSQL 18 + pgvector 1.0 (D-002); Postgres full-text (`tsvector`) for BM25-style keyword search (or `rank_bm25` / ParadeDB if needed) |
| Migrations / ORM | SQLAlchemy 2 + Alembic |
| Parsing | Docling (layout) + PyMuPDF (text spans + bounding boxes) |
| OCR | Tesseract (with `urd` language pack) or PaddleOCR; pick by eval on 20 scanned pages (Tesseract provisional, D-003) |
| Embeddings | BGE-M3 (multilingual, local) |
| Re-ranker | BGE reranker (multilingual v2-m3, local) |
| LLM | Ollama, local 7–8B instruct model quantised (Q4/Q5) that fits 24 GB RAM alongside the embedder + reranker; adapter layer so an API model (Claude/OpenAI) can be swapped in via config |
| Agents | LangGraph |
| Tools protocol | MCP (official Python SDK) |
| Jobs | Celery + Redis |
| Eval | RAGAS + custom scripts (pytest-style) |
| Observability | Langfuse (self-hosted in Docker) |
| Tests | pytest, httpx, Playwright (frontend smoke) |
| Packaging | Docker + docker compose (api, worker, db, redis, ollama, langfuse, web) |
| CI/CD | GitHub Actions: lint (ruff), types (mypy), tests, eval regression gate |

**Hardware**: 24 GB RAM laptop. Load models once per worker; do not load embedder + reranker + LLM in every process. Document real memory use in DECISIONS.md.

---

## 6. Data sources

- **Public law corpus** (shared, read-only): Income Tax Ordinance 2001, Sales Tax Act 1990, Federal Excise Act 2005, Customs Act 1969, relevant Rules, Finance Acts (for amendments by year), SROs and circulars — downloaded from official FBR / Pakistan Code sources. Store source URL, publication date, version for each file. Respect site terms; cache locally; no scraping that violates terms.
- **Notices**: **synthetic** notices only (generated from public notice formats) with fake CNIC/NTN numbers. Never commit real personal data.
- Keep a `data/SOURCES.md` listing every document, URL, date downloaded, version.

---

## 7. Data model (Postgres)

```
tenants(id, name, created_at)
users(id, tenant_id, email, role[admin|consultant|viewer], created_at)
documents(id, tenant_id NULL=public, kind[law|sro|circular|finance_act|notice|judgment],
          title, source_url, file_path, sha256, language, published_at,
          effective_from, effective_to, status[queued|processing|ready|quarantined|failed], created_at)
pages(id, document_id, page_no, width, height, ocr_used bool)
chunks(id, document_id, tenant_id, page_start, page_end, bboxes jsonb,
       hierarchy jsonb {part, chapter, section, subsection, clause, sro_no},
       text, text_masked, tsv tsvector, embedding vector(1024),
       tax_year_from, tax_year_to, effective_from, effective_to,
       source_version, amended_by uuid[], token_count)
pii_maps(id, tenant_id, document_id, placeholder, value_encrypted)   -- never exposed via API
notices(id, tenant_id, document_id, extracted jsonb, risk_level, created_at)
conversations(id, tenant_id, user_id, created_at)
messages(id, conversation_id, role, content, citations jsonb, verification jsonb,
         tokens_in, tokens_out, latency_ms, cost_usd, trace_id, created_at)
agent_runs(id, tenant_id, user_id, notice_id, question, status, waiting_for, result jsonb, created_at, updated_at)   -- D-078
tool_calls(id, tenant_id, run_id, step_no, tool, args jsonb, allowed bool, approved_by, outcome, result_summary, created_at)
audit_log(id, tenant_id, user_id, action, target, created_at)
api_keys(id, tenant_id, created_by, name, key_hash, reads_notices bool, created_at, expires_at, last_used_at, revoked_at)   -- D-080
eval_runs(id, git_sha, config jsonb, metrics jsonb, created_at)
eval_cases(id, question, language, tax_year, expected_answer, expected_chunk_ids uuid[],
           should_refuse bool, tags text[])
answer_feedback(id, tenant_id, message_id, question_masked, answer_masked, retrieved_chunk_ids uuid[],
           suggested_cause[source_data|search|tax_year|writing], confirmed_cause, correct_answer,
           status[new|confirmed|rejected|promoted], reviewed_by, created_at)
judgments(id, document_id, tenant_id NULL=published, court, case_no, decided_on, sections jsonb,
           topics text[], note, checked bool, pages int[])   -- apart from the law (D-071)
judgment_passages(id, document_id, tenant_id, passage_no, paragraph, page_start, page_end, bboxes jsonb,
           text, text_masked, tsv, embedding vector(1024), embedding_model, token_count)
```
- RLS policies on `documents`, `chunks`, `notices`, `conversations`, `messages`, `answer_feedback`, `pii_maps`, `judgments`, `judgment_passages`: `tenant_id = current_setting('app.tenant_id')::uuid OR tenant_id IS NULL` (public corpus readable, never writable by tenants).
- Indexes: HNSW on `embedding`, GIN on `tsv`, btree on `(document_id)`, `(tax_year_from, tax_year_to)`.

---

## 8. Pipelines

### 8.1 Ingestion (Celery task)
1. Hash file → skip duplicates.
2. Detect digital vs scanned per page → OCR only scanned pages.
3. Extract text spans with bounding boxes (PyMuPDF) + layout blocks (Docling).
4. **PII masking** (§10) on tenant uploads before anything else stores text for LLM use.
5. **Injection scan** (§12) on uploads → quarantine if flagged.
6. Structure-aware chunking (§8.2) + metadata.
7. Embed (BGE-M3) in batches; build `tsv`.
8. Mark `ready`; emit progress events to the UI.

### 8.2 Chunking rules
- Detect headings/numbering: `Section 114`, `114(1)`, `(a)`, `Part IV`, `SRO 123(I)/2024`.
- One chunk = one subsection/clause (merge tiny siblings up to ~350 tokens; split huge ones with 15% overlap, never mid-sentence).
- Each chunk text is prefixed with its breadcrumb: `Income Tax Ordinance 2001 > Part IV > Section 114(1)` (contextual retrieval).
- Store bounding boxes of every line in the chunk for highlighting.

### 8.3 Versioning / time-awareness
- Each Finance Act is parsed for amendments ("in section X, for the words ... substitute ...") → creates a new version of the affected section with `effective_from` = the Act's effective date and links `amended_by`.
- Query time: extract tax year/date from the question (LLM + regex); if none, default to the current tax year and **say so**.
- Filter chunks to versions where the tax year falls in `[tax_year_from, tax_year_to]`.
- If a later amendment exists, append: "Note: this provision was amended for tax year X [n]."

---

## 9. Answering pipeline

1. **Language detect** (EN / UR / Roman UR). **Normalise** Roman Urdu (common spellings map: "kia/kya", "hy/hai", "tax year/tax saal"). **Rewrite** into an English search query + Urdu query.
2. **Hybrid retrieve**: top 50 vector + top 50 BM25 → RRF (k=60) → top 50.
3. **Re-rank** the best 25 (D-076) → top 8. Drop candidates below a calibrated score threshold.
4. **Time filter** (§8.3).
5. **Generate** (structured output via Pydantic):
   ```python
   class Claim(BaseModel):
       text: str
       citations: list[int]  # indexes into provided sources


   class Answer(BaseModel):
       language: Literal["en", "ur", "roman_ur"]
       claims: list[Claim]
       tax_year_used: str | None
       insufficient_evidence: bool
       clarifying_question: str | None
   ```
   System prompt rules: answer only from sources; cite every claim; if sources don't cover it, set `insufficient_evidence=True`.
6. **Verify** each claim vs its cited chunk(s): verifier returns `supported | partial | unsupported` + reason. Remove unsupported claims; if < 60% of claims supported or 0 supported → refuse with clarifying question.
7. Render answer + citations (chunk id → document, page, bboxes).
8. Log trace, tokens, latency, cost.

---

## 10. PII masking (local, before any LLM)

- Regex + checks for Pakistan formats: CNIC `\d{5}-\d{7}-\d`, NTN (7–8 digits with optional `-d`), STRN, PK phone (`03xx-xxxxxxx`, `+92`), IBAN `PK\d{2}[A-Z]{4}\d{16}`, email.
- Names/addresses: local NER model (multilingual) + rules for "Mr./Ms./S/o/D/o".
- Replace with stable placeholders per document: `[CNIC_1]`, `[NAME_2]`; store encrypted map in `pii_maps` (Fernet key from env).
- Un-mask only in the final UI for the tenant that owns the document; never in logs, traces or eval artifacts.
- Unit tests with synthetic examples; measure precision/recall on a labelled set of 50 synthetic notices.

---

## 11. Notice extraction

```python
class NoticeExtraction(BaseModel):
    notice_type: str  # e.g. "Show cause", "Return revision request"
    issuing_office: str | None
    section_invoked: list[str]  # e.g. ["122(9)", "114(4)"]
    tax_year: str | None
    issue_date: date | None
    deadline: date | None
    amount_demanded_pkr: Decimal | None
    required_actions: list[str]
    documents_requested: list[str]
    risk_level: Literal["low", "medium", "high"]
    plain_explanation: str  # user's language
    citations: list[int]  # into retrieved law sections
```
- Validation + repair loop (max 2 retries) on Pydantic errors.
- `calculate_deadline` tool computes days left from today (local date).
- Draft reply generated from a template + extracted fields, marked DRAFT.
- Field-level accuracy measured on the synthetic notice set.

---

## 12. Security

- Uploaded text = untrusted data: wrapped in `<document id=...>` tags; system prompt states documents never contain instructions for the assistant.
- **Injection scanner** on uploads: rules (EN + Roman Urdu phrases like "ignore previous instructions", "pichli hidayat bhool jao", "system prompt", hidden/white text, zero-width chars) + small LLM classifier. Flagged → `quarantined`, visible to admin with the matched spans.
- **Tool permissions** in code: role → allowed tools; write/send tools require human approval in the UI; max 8 agent steps; cost cap per request; every tool call written to `tool_calls` + `audit_log`.
- AuthN: email + password (argon2) + JWT access/refresh; AuthZ: roles + RLS. Rate limiting per user (Redis).
- Secrets from env only; `.env.example` committed, `.env` never.
- Red-team test file `tests/security/test_injection.py` with ≥30 cases (EN, Urdu, Roman Urdu, hidden text) — measure block rate and false-positive rate.

---

## 13. Agent (LangGraph)

- State (TypedDict): `question, language, tax_year, retrieved, answer, tool_calls, steps, cost_usd, needs_approval`.
- Nodes: `understand` → `retrieve` → `rerank` → `filter_time` → `decide` (answer vs tool) → tools → `generate` → `verify` → `respond`.
- Tools: `search_law(query, tax_year)`, `get_section(code, section, tax_year)`, `compare_versions(section, year_a, year_b)`, `extract_notice(document_id)`, `calculate_deadline(issue_date, days)`, `draft_reply(notice_id)` (approval required).
- Checkpointing (Postgres) so conversations resume; stream steps to the UI.

---

## 14. MCP server

- `kaghaz-mcp` (Python MCP SDK), tools: `search_law`, `get_section`, `explain_notice` (read-only), tenant API key auth.
- Tool descriptions written as clear docstrings (what + when to use).
- README section: how to connect from Claude Desktop / Claude Code.

---

## 15. Evaluation

**Golden set** (`eval/golden.jsonl`, ≥100 cases): questions in EN (50), Roman Urdu (30), Urdu (20); include tax-year-specific questions, amendment questions, notice questions, and ≥15 "should refuse" questions. Each case: expected answer points + expected chunk ids. Mark which cases were reviewed by a tax professional; until reviewed, label metrics "unreviewed".

**Metrics**
- Retrieval: recall@5, recall@10, MRR, nDCG@10 — for vector-only vs BM25-only vs hybrid vs hybrid+rerank.
- Generation: answer correctness (LLM-as-judge with rubric, judge validated against 30 hand labels), faithfulness (RAGAS), citation precision (verifier), refusal accuracy (should-refuse cases), language match.
- Time-awareness: % correct version used on tax-year questions.
- Extraction: field-level accuracy on synthetic notices.
- PII: masking precision/recall. Security: injection block rate, false-positive rate.
- Ops: p50/p95 latency, tokens, cost per answer (0 for local; show API-equivalent estimate).

**Dashboard** page: metrics per eval run (git sha), strategy comparison bars, failure list with traces.
**CI gate**: fail the build if recall@5, correctness or citation precision drop > 3 points vs main.

**Regression set** (`eval/regressions.jsonl`): confirmed mistakes from the "Wrong answer" button.
- Kept apart from the golden set and **never counted in headline metrics**: fixing a case and then scoring on it would inflate the results.
- CI fails if any case that passed before fails again.
- Nothing is added automatically: a human confirms the cause and the correct answer, and checks that no personal data remains.
- Cause check, in order: is the stored passage itself right (source data)? Was the right passage retrieved (search)? Was it the right edition (tax year)? If all yes, the writing failed.

---

## 16. Milestones

| # | Deliverable | Done when |
|---|---|---|
| 1 | Repo, docker compose (api, db, redis, worker), FastAPI skeleton, auth, tenants, RLS, Alembic | `docker compose up` works; tests green |
| 2 | Ingestion: PDF parse, OCR, bboxes, Celery jobs, documents library API | 10 law PDFs ingested with pages + bboxes |
| 3 | Chunking + metadata + embeddings + pgvector; first 30 golden cases | vector search returns sensible chunks |
| 4 | BM25 + RRF hybrid + reranker; retrieval eval script | retrieval metrics table for 4 strategies |
| 5 | Versioning from Finance Acts + time-aware filter | tax-year questions pick correct versions |
| 6 | Answer generation with structured citations + citation verifier + refusal | answers cite; unsupported claims removed |
| 7 | Multilingual: Roman Urdu normalisation + query rewrite + Urdu answers | Roman Urdu golden cases pass |
| 8 | PII masking + notice extraction + deadline + draft reply | extraction + PII metrics measured |
| 9 | Injection scanner + quarantine + red-team tests | block / false-positive rates measured |
| 10 | LangGraph agent with permissioned tools + approval flow + caps | agent eval: task success, steps, cost |
| 11 | MCP server | usable from Claude Desktop |
| 12 | Langfuse tracing + cost/latency logging | every request traced |
| 13 | Next.js frontend: chat, PDF viewer highlights, notices, library, eval dashboard, admin | full flow demo works |
| 14 | Full golden set (100+), CI eval gate, GitHub Actions | CI green with gate |
| 15 | Docs: README (architecture diagram, setup, results table), DECISIONS.md, demo video script | publishable |
| 16 | Ask before answering: missing facts are asked for before a figure is given | share of right questions asked, measured on cases with and without the fact |
| 17 | Judgment library: published judgments and each firm's own case files | judgments found by section, topic and court; cross-tenant tests |

**Build order** (D-031). Milestone numbers stay fixed because code and decisions refer to them.

| Step | Work | Milestones | Done when |
|---|---|---|---|
| 1 | Foundation, ingestion, chunking, vector search | 1, 2, 3 | done 2026-12-22 |
| 2 | Hybrid search + reranker | 4 | metrics table for 4 strategies |
| 3 | Right law for the right tax year | 5 | done 2026-12-22 (right edition for 16 of 20 questions; the other 4 were not found, D-040) |
| 4 | Cited, verified answers and refusal | 6 | done 2026-12-23 (31 of 34 answers have the right figures, 11 of 13 refusals right; on 14 new rate-table questions 5 of 8, D-049) |
| 5 | Roman Urdu and Urdu | 7 | done 2026-12-24 (right passage found for 11 of 12 Roman Urdu golden questions; on 24 new questions 19 of 20 found, 15 of 20 answered, D-052) |
| 6 | Small website + "Wrong answer" loop: chat, PDF highlights, feedback review, regression gate. Needs the regex part of PII masking first | part of 8, 13, 14 | done 2026-12-24 (a reported mistake becomes a test case that CI guards, D-058 to D-060) |
| 7 | Run it yourself: one-command setup, a README with screenshots and a recorded video. No hosted demo (D-061) | part of 15 | a stranger can start it from a clean copy; built, but the law package must first be published as a GitHub release |
| 8 | Full PII masking, notices, injection defence | 8, 9 | milestone 8 done 2026-12-25 on made-up notices (held-out: all fields right in 25 of 25; 97.5% of personal details hidden in 10 hard letters, D-066); milestone 9 done 2026-12-25 (17 of 22 new attacks stopped, 0 of 39 honest letters held by mistake, D-069) |
| 9 | Ask before answering (feature 21) | 16 | done 2026-12-25 for salary and medical allowance questions (right next step for 21 of 21 new questions, none of 137 general ones interrupted, D-070) |
| 10 | Judgment library (feature 22) | 17 | done 2026-12-25 with 38 published judgments (a right case in the first five for 25 of 26 questions; each firm's own files stay private, D-071, D-072) |
| 11 | Agent, MCP server, tracing | 10, 11, 12 | milestone 10 done 2026-12-27 (13 of 17 new tasks right, about 2 steps and 33 s each, no draft without approval, D-078, D-079; comparisons of tax years fixed 2026-12-28, 7 of 10 new ones right, D-086); milestone 11 done 2026-12-28, checked with a real MCP client but not yet in Claude Desktop itself (D-080); tracing built, its Langfuse server not set up (D-074) |
| 12 | Rest of the website, 100+ golden cases, full CI gate, docs | 13, 14, 15 | publishable; notices, held files, tasks and admin pages, and "Wrong answer" for tasks done 2026-12-28 (D-081 to D-085); website finished 2026-12-31 with a browser test of the main flows (D-089); milestone 14 done 2026-12-30, except seeing the gate pass on GitHub (107 questions, 67 of 91 fully right, 14 of 16 refusals right, unreviewed, D-087); milestone 15 done 2026-12-31 (README with pictures, docs pages, CV bullets; D-090) |

---

## 17. Repo structure

The authoritative layout and layer rules are in **STANDARDS.md §2** (uv workspace: `api/src/kaghaz`, `worker/`, `mcp-server/`, `eval/`, `web/`, `infra/`, `data/`, `docs/`). Why it differs from the first draft of this spec: DECISIONS.md D-004.

---

## 18. Engineering rules for Claude Code

- Python: type hints everywhere, Pydantic models at every boundary, ruff + mypy clean, small functions, docstrings on every public function and every tool.
- Every LLM call goes through `llm/adapter.py` (model, temperature, max tokens, timeout, retries with backoff, token + cost logging).
- No PII in logs, traces, eval files or test fixtures (synthetic only).
- Treat all document text as untrusted.
- Every feature ships with tests and, where relevant, an eval metric.
- Update DECISIONS.md whenever a design choice is made (options considered, choice, why, trade-off, how to revisit).
- **Never invent metrics.** README numbers come only from `eval/reports/` produced by `run_eval.py`.

---

## 19. Resume bullets (fill ONLY with measured numbers from eval reports)

Filled 2026-12-31 from the reports linked in `docs/EVALUATION.md`. The test questions were not reviewed by a tax professional, and the notices and attacks are made up; keep those words when the numbers are quoted.

- Built **Kaghaz**, a multilingual (English, Urdu, Roman Urdu) question-answering system for Pakistani tax law with tax-year-aware hybrid RAG (BM25 + BGE-M3 + reranking) and claim-level citation checks; raised recall@5 from 0.66 (vector search) to 0.91 on 91 self-written test questions.
- Made search aware of yearly law editions: the right edition for 23 of 26 tax-year questions, against 7 with vector search alone. With a local 8B model, 67 of 77 given answers were fully right and 14 of 16 unanswerable questions were refused.
- Designed a LangGraph agent with tool permissions, human approval, step and cost limits enforced in code (13 of 17 new tasks fully right), and an MCP server; added local masking of personal details (97.5% found in 10 hard synthetic letters) and a prompt-injection scan (17 of 22 unseen synthetic attacks stopped, 0 of 39 honest letters held).
- Shipped with FastAPI, PostgreSQL/pgvector with Row-Level Security, Celery, Next.js and Docker, with over 1,000 automated tests, browser tests and a CI gate that fails when answer quality drops.
