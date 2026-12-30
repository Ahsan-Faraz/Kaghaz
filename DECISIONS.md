# Design decisions (ADR log)

Format: **ID · date · status** — context · options · decision · why · trade-off · revisit when.
Newest last. Never delete an entry; supersede it.

---

### D-001 · 2026-12-21 · accepted — Python 3.14 instead of 3.12
- **Context:** CLAUDE.md §5 fixed Python 3.12; the brief is "latest stable of everything". 3.15 is out but presidio and several ML wheels (tokenizers, safetensors, PyMuPDF) have no cp315 builds yet.
- **Options:** 3.12 (spec) · 3.14 · 3.15.
- **Decision:** 3.14.
- **Why:** newest version with wheels for every dependency (torch, docling-parse, PyMuPDF, asyncpg, psycopg, argon2, tokenizers checked 2026-12-21). Gains `uuid.uuid7()`, deferred annotations, better asyncio debugging.
- **Trade-off:** spec text changed; slightly newer than some libraries' main CI targets.
- **Revisit:** when all deps ship cp315 wheels.

### D-002 · 2026-12-21 · accepted — PostgreSQL 18 + pgvector 1.0.0
- **Context:** spec said PG16. PG19 exists but is recent.
- **Decision:** `pgvector/pgvector:1.0.0-pg18`.
- **Why:** rule for stateful infra = newest major with a year of patches and ecosystem support; DB majors need dump/restore, so we don't chase .0 releases. PG18 adds async I/O (faster scans) and native `uuidv7()`.
- **Revisit:** mid-2027 for PG19.

### D-003 · 2026-12-21 · accepted — Tesseract over PaddleOCR (provisional)
- **Context:** spec says pick by eval on 20 scanned pages. PaddlePaddle has no Python 3.14 wheels.
- **Decision:** Tesseract (`eng` + `urd`) in the worker image; PaddleOCR can still be benchmarked in a separate 3.13 venv for the comparison.
- **Revisit:** milestone 2 OCR eval; if PaddleOCR wins clearly, run it as a separate OCR service.

### D-004 · 2026-12-21 · accepted — Package layout: uv workspace, `kaghaz` import name, `src/` layout
- **Context:** spec §17 shows `api/app/...`, `mcp/`.
- **Decision:** uv workspace with members `api` (import `kaghaz`), `worker` (`kaghaz_worker`), `mcp-server` (`kaghaz_mcp`), `eval` (`kaghaz_eval`); `src/` layout; ORM models in `kaghaz/db/models/`; feature slices in `kaghaz/modules/`.
- **Why:** `app` is a collision-prone top-level name once the worker and eval import the core; `src/` prevents accidentally importing un-installed code; a top-level folder named `mcp` can shadow the official `mcp` SDK; ORM models must sit below `rag`/`ingest` in the layer graph.
- **Trade-off:** paths differ from the spec text (spec §17 now points to STANDARDS.md §2).

### D-005 · 2026-12-21 · accepted — MCP server is an HTTP client of the API
- **Options:** import the core and hit the DB directly · call the API.
- **Decision:** call the API with a tenant API key.
- **Why:** one place for authN/authZ, RLS, rate limiting and audit; MCP process needs no DB credentials and loads no models (RAM budget).
- **Trade-off:** extra network hop.

### D-006 · 2026-12-21 · accepted — CPU-only PyTorch wheels
- **Why:** default Linux torch wheels pull several GB of CUDA libs; the target is a 24 GB laptop without a GPU. Images shrink substantially.
- **Revisit:** if a GPU becomes available.

### D-007 · 2026-12-21 · accepted — Least-privilege DB roles
- **Decision:** `kaghaz_owner` (migrations, not superuser), `kaghaz_app` (runtime, not owner, `NOBYPASSRLS`), `kaghaz_ingest` (public corpus writes). Tenant tables `FORCE ROW LEVEL SECURITY`. Tenant id set per transaction with `set_config(..., true)`.
- **Why:** table owners and superusers bypass RLS; transaction-local settings are safe with connection pooling.

### D-008 · 2026-12-21 · accepted — TypeScript 6.0 (not 7.x)
- **Why:** typescript-eslint 8.76 and eslint-config-next 16.5 declare `typescript <6.1`. Revisit when they support 7.x.

### D-009 · 2026-12-21 · accepted — Embeddings/reranker via sentence-transformers (not FlagEmbedding)
- **Why:** one maintained library loads both BGE-M3 (dense) and bge-reranker-v2-m3 (CrossEncoder); fewer deps. BGE-M3 sparse/colbert outputs are not needed because BM25 comes from Postgres full-text.
- **Revisit:** if the retrieval eval shows BGE-M3 sparse beats Postgres BM25.

### D-010 · 2026-12-21 · closed by D-062 — PyMuPDF licence (AGPL-3.0)
- **Context:** PyMuPDF is AGPL or commercial. Fine for an open-source portfolio repo; a closed SaaS would need a licence or a swap (pypdfium2 + Docling's own bbox output).
- **Revisit:** before any commercial use.

### D-011 · 2026-12-21 · open — Default local LLM
- **Context:** `qwen3:8b` placeholder (good Urdu coverage, fits Q4 in ~6 GB). To be chosen by eval in milestone 6 against 1–2 alternatives; real memory use recorded here.

### D-012 · 2026-12-21 · accepted — ESLint 9.39 (not 10.x)
- **Context:** eslint-config-next 16.5.3 bundles eslint-plugin-react / jsx-a11y / import, which declare `eslint <=9`. ESLint 9 is marked deprecated on npm.
- **Decision:** ESLint 9.39.5 until the Next config's plugins support 10. `openapi-typescript` (codegen CLI) is allowed to run with TS 6.0 via `pnpm-workspace.yaml` peer rules.
- **Revisit:** on each Dependabot bump of eslint-config-next.

### D-013 · 2026-12-21 · accepted — Tenant scoping via a session `after_begin` hook
- **Options:** set tenant once per request in a dependency transaction · set it in every service · hook on transaction begin.
- **Decision:** the session carries its tenant in `session.info`; an `after_begin` hook runs `set_config('app.tenant_id', …, true)` at the start of every transaction.
- **Why:** services can commit any number of times and every new transaction is re-scoped; nobody can forget the call; no tenant bound → empty setting → zero rows (fail closed).
- **Trade-off:** one extra round trip per transaction (sub-millisecond on a local DB).

### D-014 · 2026-12-21 · accepted — Pre-tenant login lookup through a SECURITY DEFINER function
- **Context:** `users` is under forced RLS, but login only knows an email.
- **Decision:** `kaghaz_auth_user_by_email(email)` owned by `kaghaz_auth` (NOLOGIN, BYPASSRLS, column-level SELECT on `users`), EXECUTE granted only to `kaghaz_app`. `kaghaz_owner` may `SET ROLE kaghaz_auth` (to assign ownership) but does not inherit its bypass.
- **Why:** keeps RLS on `users` without a policy loophole the whole app could use.
- **Refresh tokens** are not under RLS (looked up by a 256-bit token hash before a tenant is known, hold no tenant content); they carry `tenant_id` so the session is re-scoped right after lookup.

### D-015 · 2026-12-21 · accepted — Refresh tokens: opaque, rotated, family reuse detection
- Access JWT 15 min (HS256 pinned). Refresh token: 48 random bytes, SHA-256 stored, HttpOnly + SameSite=Strict cookie scoped to `/api/v1/auth`, rotated on every use; presenting a rotated/revoked token revokes the whole family and is audited.
- **Trade-off:** two truly concurrent refreshes from the same tab trip reuse detection; the web client must serialise refreshes.

### D-016 · 2026-12-21 · open — `ragas` pulls `scikit-network`, which has no Python 3.14 Windows wheel
- **Context:** found during milestone 1; local install uses `uv sync --all-packages --no-install-package scikit-network`. `kaghaz-eval` is not needed until milestone 4.
- **Options for milestone 4:** run eval in the Linux container/CI (check for a cp314 manylinux wheel) · drop ragas and implement faithfulness with our own LLM-judge (we already need one for correctness) · install MSVC build tools.
- **Revisit:** milestone 4.

### D-017 · 2026-12-21 · accepted — Store every text line with its bbox in `page_lines`
- **Context:** spec §7 keeps bboxes on `chunks`, which arrive in milestone 3; ingestion (M2) must keep the evidence for highlighting and chunking.
- **Decision:** `page_lines(document_id, tenant_id, page_no, line_no, text, bbox[4], font_size, is_bold, source pdf|ocr, confidence)`, top-left-origin PDF points (what PDF.js uses). `pages.layout` (JSONB) keeps Docling regions. Chunks (M3) are built from these rows and copy the bboxes they cover.
- **Why:** re-chunking (strategy experiments in the eval) never needs re-parsing or re-OCR; the viewer can highlight any line.
- **Trade-off:** more rows (~40 lines/page); indexed by (document_id, page_no, line_no).

### D-018 · 2026-12-21 · accepted — Docling for layout only; OCR by Tesseract; table structure off for now
- Docling's own OCR is off (scanned pages go to Tesseract, D-003); `do_table_structure=False` keeps CPU/RAM low. Layout failure is logged and ingestion continues with text only.
- **Revisit:** milestone 3 — if rate tables (e.g. First Schedule) chunk badly, enable table structure and measure the cost.

### D-019 · 2026-12-21 · accepted — Upload hardening details
- Body size enforced by ASGI middleware that counts streamed bytes (catches chunked uploads before multipart spooling), then again while hashing.
- PDFs are validated from bytes, not a path: on Windows PyMuPDF kept a handle open after a parse error, which broke cleanup and turned a 422 into a 500 (found by the integration tests).
- Storage is content-addressed (`<tenant|public>/<sha256>.pdf`); user filenames are only used as a sanitised display title; downloads use a generic filename.
- Public corpus is written only through the `kaghaz_ingest` role (policy `tenant_id IS NULL` for that role alone); tenant sessions can read it but updates match zero rows and deletes fail.
- Tenant uploads are always `kind=notice` in M2; corpus documents come from the operator CLI and a manifest.

### D-020 · 2026-12-21 · accepted — Detect scanned regions per image, merge OCR with real text
- **Context:** in the real FBR corpus, gazette pages (Finance Acts, parts of the Income Tax Rules) are a scanned body image under a typed header line. The first rule ("page text < 25 chars and has an image") treated them as digital: 1,194 of 4,263 pages would have lost their body text.
- **Options:** page-level char threshold (misses header-over-scan); OCR every page with an image (slow, duplicates text); per-image check.
- **Decision:** a page needs OCR when a drawn image covering ≥ 10% of the page holds < `ocr_min_chars` characters of real text inside its area. The page is OCR'd; PDF text lines are kept exactly, and OCR lines are added only inside those image regions and not over existing text.
- **Trade-off:** a text-free figure or chart covering ≥ 10% of a page is also OCR'd (cost only, little noise in practice).
- **Revisit:** milestone 3 chunk quality on OCR'd pages; per-document OCR language if Urdu notices appear.

### D-021 · 2026-12-21 · accepted — torch 2.14.1 + torchvision 0.29.1 (CPU), not torch 2.16.0
- **Context:** torch 2.16.0 (released 2026-12-17) has no matching torchvision yet. uv resolved torchvision 0.29.2 (built for torch 2.15) next to torch 2.16.0; Docling's layout model then failed in the worker with `operator torchvision::nms does not exist`. Found on the first real corpus run; unit tests don't load the model.
- **Decision:** pin the newest pair that both exist on the CPU index: torch 2.14.1+cpu with torchvision 0.29.1+cpu (both routed to `pytorch-cpu`).
- **Revisit:** when a torchvision CPU build for torch ≥ 2.15 lands for cp314; bump both together and re-run layout on a sample. Add a `slow` smoke test that loads the layout model so this can't regress silently.

### D-022 · 2026-12-21 · accepted — Ingestion runs in resumable page slices
- **Context:** one Celery task per document hit two limits on real statutes: the 30-minute task limit (the Income Tax Rules have 1,198 pages, 719 needing OCR) and a retry restarting from page 1. Docling also converted the whole file in one call.
- **Decision:** each task run processes `KAGHAZ_INGEST_PAGES_PER_TASK` pages (default 50, layout for that page range only), commits progress every 10 pages, then re-queues itself. A `processing` document resumes after its last committed page; any other state starts at page 1.
- **Why:** bounded task time and memory, crash/restart safe, and a tenant's notice can interleave with a long statute instead of waiting hours.
- **Trade-off:** more task messages; Docling re-opens the PDF per slice (small overhead measured at ~1 page/s overall on CPU).

### D-023 · 2026-12-21 · accepted — Redis runs as uid 999 instead of adding capabilities
- Redis 8's entrypoint drops privileges with `setpriv`, which needs `CAP_SETPCAP` under `cap_drop: [ALL]`. Starting as the image's own `redis` user skips that step, so the container now runs with no added capabilities at all.

### D-024 · 2026-12-21 · accepted — OCR language follows the document; low-confidence OCR lines are kept but flagged
- **Context:** on the first full corpus run, `eng+urd` OCR on English statutes produced Urdu-script text on hard pages: 54% of the Income Tax Rules' OCR lines (mostly illegible e-filing portal screenshots) and ~6% of the Finance Acts. With `eng` alone those pages give Latin noise and no false Urdu.
- **Decision:** `documents.language` picks the Tesseract model (`en` → `eng`, `ur` → `urd`, unknown/mixed → `KAGHAZ_OCR_LANGUAGES`, default `eng+urd` for tenant notices). The corpus manifest sets `language` per file. Every OCR line keeps its mean word confidence (0–1).
- **Trade-off:** a mislabelled document gets the wrong model; tenant notices still use both models.
- **Revisit:** milestone 3 — choose a confidence floor below which OCR lines are kept for highlighting but left out of chunk text, measured on retrieval eval.

### D-025 · 2026-12-22 · accepted — Chunk only clean, current law: footnotes and repealed text are left out
- **Context:** FBR's consolidated PDFs print amendment notes under the text, often with the full *repealed* wording or rate tables. In the Income Tax Ordinance about 40% of the characters are such notes. Recent repeals (2024–2026) are printed larger than the body, so a font-size rule alone let old tax slabs through as if they were current.
- **Options:** (a) index everything and rely on the model to notice; (b) filter by font size; (c) filter by each document's own footnote size *and* by the wording of amendment notes.
- **Decision:** (c), in `ingest/clean.py`, together with running heads, contents pages, watermarks and OCR lines below 0.6 confidence (`KAGHAZ_OCR_MIN_CONFIDENCE`). Raw lines stay in `page_lines`.
- **Update (milestone 5):** comparing two editions showed repealed wording still leaking where its last line is printed larger or it runs onto the next page. Both are now removed. Income Tax Ordinance sections that differ between the 2025 and 2026 editions with no amendment explaining it fell from 14 to 7 (100C, 116, 136, 205, 22, 4, 63); Sales Tax Act: 1 (47AAA).
- **Trade-off:** rules are tuned to FBR's layout. Known leftovers: a handful of chunks in the two Ordinance editions still contain part of a note, and about 5 pages of the Income Tax Rules lose some body text next to a note.
- **Revisit:** milestone 5, which reads the same notes to build amendment history; milestone 4 for the 0.6 floor, which has not been tuned on an eval.

### D-026 · 2026-12-22 · accepted — Sections must look like headings and continue the numbering
- **Decision:** `ingest/legal.py` accepts a section only if it is bold or titled (`127. Appeal …—`) and its number moves forward by at most 25. Finance Acts additionally ignore quoted sections of other laws. One chunk is one subsection or clause: siblings merge up to 350 tokens, pieces over 512 are split at sentence ends with 15% overlap, and no chunk crosses a section.
- **Why:** plain numbering also matches table rows, HS codes and quoted text.
- **Trade-off:** a law that skips more than 25 section numbers would need a higher limit.

### D-027 · 2026-12-22 · accepted — Tenant uploads are not chunked or embedded yet
- **Decision:** `index_document` skips any document with a tenant. **Why:** masking (milestone 8) and the injection scan (milestone 9) must run before upload text is prepared for a model. **Revisit:** milestone 8.

### D-028 · 2026-12-22 · accepted — Embeddings: BGE-M3 dense vectors, pinned revision, resumable
- **Decision:** weights pinned by commit; each vector stores its `embedding_model`, and search compares only vectors from the same model. Chunks are saved first and embedded in committed batches, so an interrupted run continues. HNSW with iterative scans keeps results complete when RLS or document filters remove candidates.
- **Measured (2026-12-22, laptop CPU, 6 threads):** 5,365 chunks embedded in about 51 minutes; 2.4 GB peak memory for the model process in a 16-chunk test. At this size Postgres prefers an exact scan (43 ms for the top 50) over the HNSW index.
- **Trade-off:** changing the model means re-embedding everything.

### D-029 · 2026-12-22 · accepted — Golden cases point to a law, a place and a phrase, not chunk ids
- **Context:** CLAUDE.md §15 asks for expected chunk ids, but ids change on every re-chunk.
- **Decision:** each expected passage names the law, section (or schedule division) and a phrase the chunk must contain; the eval resolves it to chunks at run time and stops if any passage no longer exists. Either edition of a law counts for now.
- **Trade-off:** correct-edition accuracy is not measured until milestone 5. All cases are unreviewed by a tax professional.

### D-030 · 2026-12-22 · accepted — Keep the first retrieval baseline as it is, weak spots included
- **Context:** vector-only recall@5 is 0.643 overall: English 0.929 (14 cases), Urdu 0.833 (6), Roman Urdu 0.000 (8). Report: `eval/reports/retrieval-20261222T100215Z.md`.
- **Decision:** do not tune chunking or questions to these 28 cases. Roman Urdu is expected to need the normalisation and rewriting of milestone 7; exact terms should gain from BM25 and reranking in milestone 4.
- **Trade-off:** groups are small, so one case moves a language score by 7 to 17 points.

### D-031 · 2026-12-22 · accepted — Build a live, testable slice first; add "every mistake becomes a test"
- **Context:** fifteen milestones in sequence put the first usable website at number 13. A finished, live slice is worth more than many half-visible features.
- **Decision:** keep the milestone numbers but follow a new build order (CLAUDE.md §16): search, tax year, cited answers, languages, then a small website and a public demo, before notices, agent and MCP. Add feature 20, the "Wrong answer" loop that turns confirmed mistakes into a regression set.
- **Why a separate regression set:** scoring on questions we have already fixed would inflate the headline numbers.
- **Privacy:** saved questions can contain personal data, so regex masking moves ahead of the feedback button. The demo accepts no uploads because notice handling needs milestones 8 and 9.
- **Trade-off:** milestones 8, 13 and 14 are built in two parts. Notices, the agent and MCP arrive later.
- **Open:** demo hosting and model (a hosted model costs money; the local one needs a large server), and the licence. PyMuPDF is AGPL, which limits the choice; the repo has no licence file yet.
- **Revisit:** before step 7.

### D-032 · 2026-12-22 · accepted — Keyword search is BM25 computed in SQL over the existing full-text column
- **Context:** Postgres' `ts_rank` ignores how rare a word is.
- **Options:** `rank_bm25` in Python (loads the corpus into every process and bypasses RLS), ParadeDB (another extension and image), BM25 in SQL over `tsv`.
- **Decision:** SQL, with standard k1=1.2 and b=0.75, untuned. Any matching word counts. All statistics are computed under RLS, so one tenant's text never affects another's scores.
- **Trade-off:** word statistics are recomputed per query (median 224 ms on 5,365 chunks). The index uses English stemming, so an Urdu-script question finds nothing until milestone 7 adds an English rewrite.
- **Revisit:** when the corpus grows about tenfold, or latency matters.

### D-033 · 2026-12-22 · accepted — A section named in the question is looked up directly
- **Context:** for "section 114", BM25 ranked passages that cite section 114 above the section itself.
- **Decision:** a third ranking of chunks from the named section or rule, ordered by vector similarity, joins the fusion.
- **Trade-off:** a rate can sit in a schedule rather than in the named section. The one golden question that names a section (236K) is such a case: the right passage was 1st in vector search, 5th in hybrid and 1st after reranking.

### D-034 · 2026-12-22 · accepted — Hybrid search plus reranker is the retrieval pipeline; its speed is an open problem
- **Measured** (28 unreviewed cases, `eval/reports/retrieval-20261222T113415Z.md`): recall@5 is 0.643 vector, 0.429 BM25, 0.607 hybrid, 0.786 hybrid + rerank.
- **Decision:** hybrid + rerank. Hybrid alone is slightly *worse* than vector (one case), but it supplies candidates the reranker needs: three of the questions answered in the top 5 after reranking were missing from vector's top 50.
- **Not measured:** vector + rerank without BM25, and smaller candidate lists.
- **Problem:** reranking 50 passages takes a median of 38.6 s on the laptop CPU (6 threads). Options to measure: rerank about 20 candidates, skip the duplicate passages of the two editions once milestone 5 picks one, int8/ONNX, a hosted GPU.
- **Revisit:** after milestone 5, and before any live chat.

### D-035 · 2026-12-22 · accepted — One edition of a law = the law for the tax years it was in force
- **Context:** an answer must use the law of the tax year asked about. Finance Acts describe changes as instructions ("for the word X, substitute Y"), and FBR also publishes the full text after each Act.
- **Options:** (a) rebuild every past version by applying the Finance Acts' instructions; (b) load FBR's own edition for each year and date it.
- **Decision:** (b). `effective_from` is set per edition in `data/corpus.toml`: 1 July, when the Finance Act it includes takes effect. An edition ends when the next edition of the same law starts (`ingest/versions.py`). Which Act an edition includes was checked in its text. Tax year N runs from 1 July N-1 to 30 June N.
- **Why:** applying edits to OCR'd text would create law nobody published, and one mistake would be a wrong answer with a convincing citation.
- **Trade-off:** changes made during a tax year are not separated. A procedural rule may depend on the date of an event rather than the tax year. Coverage: Income Tax Ordinance 2023 onwards, Sales Tax Act 2024 onwards, the other laws only 2027.
- **Revisit:** when a mid-year change matters for a real question, or when more editions are added.

### D-036 · 2026-12-22 · accepted — Finance Acts are read for "what changed", at section level
- **Decision:** `ingest/amendments.py` reads which section or schedule division each instruction changes. The older edition's passages for that place get `amended_by`, which gives the note "changed by Finance Act, 2026 from tax year 2027".
- **Checked against the real difference between editions:** 42 of the 43 Income Tax Ordinance sections named by the Finance Act 2026 differ, and 16 of 16 for the Sales Tax Act.
- **Trade-off:** the note says the *section* changed, not that the quoted sentence did. The scanned Finance Act 2025 gives only 31 instructions and none for income tax, and the Acts of 2023 and 2024 are not loaded, so notes are missing for changes before tax year 2027. The right edition is still used.
- **Revisit:** milestone 6, when the note is shown in answers.

### D-037 · 2026-12-22 · accepted — The tax year is read from the question by rules, not a model
- **Decision:** `rag/timefilter.py` handles years, ranges ("2025-26"), dates ("August 2025" is tax year 2026) and words like "last year" in English, Urdu and Roman Urdu, and ignores law names, SRO numbers and amounts. With no year in the question, the current tax year is used and marked as assumed.
- **Why:** instant, free, testable, and it cannot invent a year. The spec's "LLM + regex" keeps the LLM part for milestone 7, if real questions show the rules missing cases.
- **Trade-off:** a bare "2023" is read as tax year 2023, although some people mean the calendar year.

### D-038 · 2026-12-22 · accepted — The year filter runs inside each search, and a missing year returns nothing
- **Decision:** the vector, keyword and named-section searches all filter by tax year in SQL. Filtering after the search would let five near-identical editions fill the top 50. Public law without dates is left out when a year is set; a tenant's own documents stay in.
- **Trade-off:** laws loaded only as a 2026 edition (Customs, Federal Excise, Rules) return nothing for earlier years. Refusing beats quoting the wrong year's law.

### D-039 · 2026-12-22 · accepted — Identical text shares one vector across public editions
- **Decision:** when a document is indexed, passages whose exact text already has a vector from the same model reuse it. Only public documents are read, so nothing crosses from a tenant.
- **Why:** most sections do not change from year to year, and embedding is the slow step on this laptop.

### D-040 · 2026-12-22 · accepted — Keep the year filter and rerank 50; speed and Roman Urdu stay open
- **Measured** (47 unreviewed cases, up to five editions, `eval/reports/retrieval-20261222T134856Z.md`): the right edition is used for 5 of 20 tax-year questions with plain hybrid search, 12 with the filter, 15 when reranking 20 passages and 16 when reranking 50.
- **The 4 misses** are passages not found in the top 10, not a wrong edition: the filter cannot return one.
- **Adding three more years:** on the 39 questions shared with the previous run (`retrieval-20261222T122336Z.md`), filter + rerank stays at 32 found in the top 5, while unfiltered hybrid falls from 22 to 17.
- **Common failure:** short rate divisions lose to long passages that repeat "rate of tax" (Seventh Schedule paragraphs 7D and 7E). Milestone 7's query rewriting is the next thing to try, before tuning anything on these cases.
- **Reranking 20 instead of 50** takes about 16 s instead of 39 s and loses 3 of 47 at recall@5. Neither is fast enough for a live site.
- **Limit:** the same person wrote the year rules and the questions, so 51 of 51 years read correctly is optimistic.

### D-041 · 2026-12-22 · accepted — Test settings override every database address
- **Context:** an integration test without the `stack` fixture read the ingest address from `.env` and ran against the live local database, depending on random test order. No data was lost: its synthetic rows were removed and re-dating the editions gives the same result.
- **Decision:** the shared test settings now point the app, ingest and Redis addresses at a dead port, so such a test fails instead of connecting.

### D-042 · 2026-12-23 · accepted — The language model runs in Ollama on the host, not in a container
- **Context:** the laptop has a 6 GB NVIDIA card. The user already had the Ollama installer, so the 3.5 GB image was not needed.
- **Decision:** `KAGHAZ_OLLAMA_BASE_URL` defaults to the host (`host.docker.internal`). The container stays available with `--profile llm`. Ollama listens on 127.0.0.1 only.
- **Measured:** `qwen3:8b` (Q4_K_M) with 8,192 tokens of context takes 6.6 GB, of which 87% runs on the card and 13% on the CPU.
- **Trade-off:** the host has version 0.13.2 while STANDARDS §13 pins 0.40.25 for the container, so results can differ between the two. On Linux the containers also need `extra_hosts: host.docker.internal:host-gateway`.
- **Revisit:** when Ollama is updated: run the answer eval again, because a new version can change answers.

### D-043 · 2026-12-23 · accepted — A claim is checked twice: numbers by code, meaning by a second model call
- **Decision:** `rag/verify.py` first compares every number in a claim with the cited passages (any script, English words, million/lakh/crore, percentages separately). Only claims that pass go to the checking prompt, which sees the claim, the question, the tax year and the cited passages. Unsupported claims are removed; under 60% fully supported means refusal.
- **Repeated claims count once**, with only the citations that passed. The model often repeats a fact once per document, and the bad copies outvoted the good one.
- **Trade-off:** writer and checker are the same 8B model, so they can make the same mistake. "Fully supported (own verifier)" in the report is therefore not a correctness score.
- **Revisit:** when a different or larger checking model is available.

### D-044 · 2026-12-23 · accepted — Code fixes the tax year and the refusal wording; the model only writes claims
- **Decision:** the model is told the tax year and never asked for it, unlike `tax_year_used` in the spec's draft schema: the search already fixed it. The question back to the user is a fixed text per reason and language; the model's own question is used only if it is short and has no numbers or links.
- **No relevance cut-off:** the best passage for "capital gains tax in the United States" scores 0.79 and for a good Roman Urdu question 0.003, so no threshold separates them. The model decides whether the passages answer the question.

### D-045 · 2026-12-23 · accepted — Chat answers from public law only until uploads are masked and scanned
- **Context:** row-level security lets a tenant search its own uploads, and their text would go to the model unmasked (`text_masked` is empty until milestone 8) and unscanned (milestone 9).
- **Decision:** the answering pipeline searches with `public_only=True`, applied inside all three searches. Identifiers in the question itself are masked by pattern (`privacy/pii.py`); names and addresses are not detected yet.
- **Revisit:** milestones 8 and 9.

### D-046 · 2026-12-23 · accepted — Chat endpoint: one question at a time, JSON reply, nothing stored
- **Decision:** `POST /api/v1/chat/answers`, all roles, 20 questions per 10 minutes per user. Models load once at startup (`KAGHAZ_CHAT_ENABLED=false` skips them). A semaphore lets one question run at a time. The database transaction ends before reranking, because the server closes transactions idle for 60 s.
- **Not done yet:** STANDARDS §4 asks for streaming. An answer cannot be shown before it is checked, so only progress steps could be streamed; that and stored conversations come with the website (build step 6).

### D-047 · 2026-12-23 · accepted — Answers work, but flattened rate tables still cause wrong rates
- **Measured** (60 unreviewed cases, `eval/reports/answers-20261223T103012Z.md`): refused 11 of 13 that must be refused, answered 37 of 47 others, key figures right in 28 of 35, expected passage cited in 32 of 37. The model takes a median of 7.2 s and reranking about 40 s.
- **Compared with the first prompts** (`answers-20261223T101014Z.md`): 10 of 13, 31 of 47, 20 of 28, 25 of 31. Part of the gain in key figures (26 to 28) is a fix to the scorer, which could not read amounts written in words.
- **Limit:** the prompts were changed after reading failures on these same cases, so the scores are optimistic. New questions are needed to confirm them.
- **Main remaining cause of wrong rates:** the text of a table loses its columns. The bank-rate row becomes "Tax Year Tax Year 2026 Tax Year 2027 and Banking 2025 onwards Company 44% 43% 42%", and both writer and checker read 44% for 2026 (it is 43%).
- **Next:** store tables row by row with their column headings when chunking, then index and measure again. Must be done before the public demo (build step 7). Done: D-048 and D-049.

### D-048 · 2026-12-23 · accepted — Tables are read from their ruling lines and indexed one row at a time
- **Options:** Docling's table model (slow on CPU and another model to load), PyMuPDF with its layout model (about 4 s a page), PyMuPDF with ruling lines only.
- **Decision:** `ingest/tables.py` uses `find_tables(use_layout=False, strategy="lines_strict")`. Cells are stored per page in `pages.tables` (migration 0004). When indexing, each row becomes a line that repeats its headings: "Type of Company: Banking Company; Tax Year 2025: 44%; Tax Year 2026: 43%; ...".
- **`lines_strict`:** the default strategy also takes the coloured boxes behind highlighted words for cells, which made 12 sections of the Sales Tax Act 2023 edition disappear.
- **Safeguards:** a table that would lose more than 5% of its words stays as it was. Repealed tables in footnotes stay out. Headings are carried to the next page only if the first table ends its page, the next one starts its page, the column count matches and the row numbers go on; otherwise the row has no headings rather than wrong ones.
- **Row numbers stay** ("S. No. 4"), because the law refers to them.
- **Division titles** ("Division IIB: Super Tax on high earning persons") are now part of a passage's address line.
- **Checked** on the 13 documents that have tables (Finance Act 2025 and the circular have none): every number in the text is still there after the change, except one footnote marker. The few numbered places that disappeared were table or form rows mistaken for sections.
- **Trade-off:** passages with tables are longer (9,615 passages instead of 9,107). Scanned pages and tables drawn without lines are not covered.
- **Existing documents:** run `kaghaz-corpus tables`, then `kaghaz-corpus index --rebuild`.
- **Revisit:** when a scanned notice or law with an important table is added.

### D-049 · 2026-12-23 · accepted — Row-by-row tables reduce wrong rates; the rest is not a table problem
- **Measured on the 60 cases** (`answers-20261223T125018Z.md`, before `answers-20261223T103012Z.md`): key figures right 31 of 34 (28 of 35), expected passage cited 33 of 37 (32), answered 37 of 47 and refused 11 of 13 (both unchanged).
- **Measured on 14 held-out questions** about rate tables, written before the change (`eval/holdout-tables.jsonl`): key figures right 5 of 8 (`answers-20261223T114359Z.md`), before 2 of 7 (`answers-20261223T111058Z.md`). One expected answer was too strict ("8% of the income" is the law's wording) and was corrected before the second run; with it the earlier result is 3 of 7. The sample is small.
- **Search** (`retrieval-20261223T132707Z.md`): recall@5 of the best strategy stays 0.723, right edition stays 16 of 20.
- **Two golden cases** quoted the old jumbled table text to find their passage; only that quote was changed, and the 60 cases were scored again.
- **What is still wrong:** the model picks a wrong row (42% instead of 43%, now removed by the checker); the checker rejects right answers as "partial" (Rs. 25,000 for a car transfer, because a yearly reduction is not mentioned); search puts unrelated passages first for some questions, mostly Roman Urdu.
- **Rule:** the 14 questions stay out of prompt tuning. Once they are used to fix something, new ones must be written.
- **Next:** search wording in milestone 7, then the checker's treatment of "partial".

### D-050 · 2026-12-23 · accepted — Questions in Urdu and Roman Urdu are searched in English too
- **Context:** the stored law is English. The reranker and keyword search did poorly on Roman Urdu: recall@5 0.500 against 0.808 for English (`retrieval-20261223T132707Z.md`).
- **Options:** (a) spelling rules only; (b) replace the question with an English one; (c) search with both wordings and rank by the English one.
- **Decision:** (c). Common Roman Urdu words get one spelling (`rag/language.py`), then the local model writes one English question in the law's own words (`rag/rewrite.py`, `prompts/rewrite.v1.md`). Rankings of both wordings are fused; the reranker sees the English one. English questions are not touched and cost nothing extra.
- **Different from the spec:** no Urdu search query is written, because no stored document is in Urdu.
- **Safety:** the English wording is only for finding passages. The answer is written for, and checked against, the user's own question. A rewrite containing a number the user did not write is dropped, and so is a failed one; search then uses the original wording.
- **Evals stop with an error** if the model cannot be reached, because a silent fallback would be scored as if rewriting did not help.
- **Trade-off:** one more model call, about 3 to 6 s on the test laptop. A wrong translation can lead the search astray ("auction" became "purchase or transfer").
- **Revisit:** when Urdu documents are uploaded, or when a stronger embedder or reranker is tried.

### D-051 · 2026-12-23 · accepted — Numbers written as Urdu words count as numbers
- **Context:** the number check could not read "teen saal" or "پچاس ہزار", so it could neither confirm nor reject such figures.
- **Decision:** number words in both scripts are read, only directly before a unit (years, days, months, thousand, lakh and so on), because words like "ek" and "do" also mean "a" and "give".
- **Trade-off:** a number word without a unit is still not checked.

### D-052 · 2026-12-24 · accepted — Milestone 7 results: search is much better, the checker is now the main limit
- **24 held-out questions** written before the change and not used for tuning (12 Roman Urdu, 8 Urdu, 4 to refuse; `eval/holdout-multilingual.jsonl`), `answers-20261223T185538Z.md`, before `answers-20261223T174037Z.md`: passage found 19 of 20 (15), answered 15 of 20 (12), refused 4 of 4 (4). Key figures right 12 of 13; the earlier report says 7 of 11, or 8 of 11 with the number reading of D-051.
- **By language after:** Urdu answered 8 of 8 with figures right in 7 of 7; Roman Urdu found 11 of 12 but answered only 7 of 12.
- **60 golden cases** (`answers-20261223T183207Z.md`, before `answers-20261223T125018Z.md`; used for tuning): passage found 44 of 47 (41), answered 41 of 47 (37), key figures right 34 of 38 (31 of 34), refused 11 of 13 (11).
- **Search** (`retrieval-20261223T193250Z.md`): recall@5 of the best strategy 0.830 (0.723), Roman Urdu 0.833 (0.500), Urdu 0.889 (0.778), English unchanged at 0.808; right edition 17 of 20 (16).
- **What is still wrong:** the checker removes right answers as "partial" ("5 years" for amending an assessment). An answer can hold the right figure and also a misleading one: 3 years for an income tax refund plus the 1-year sales tax rule. The figure score does not notice this, so 12 of 13 is generous. The normal rate (1.25%) was given for an auction, where the law says 5%.
- **Found by a live question after scoring:** the model translated "do saal" (2 years) as "1 year", and the number rule dropped the whole rewrite. Urdu number words before a unit are now written as digits first. This changes the wording sent for one golden question (`ur-sales-tax-bank-payment`), which was asked again and answered from the same section; the reports were not run again.
- **Same live question, still wrong:** for a seller's advance tax on a Rs. 4 crore plot it answered 5% from the rule for builders and developers, not the 2.75% of the First Schedule, which section 236C refers to and search did not return. The checker accepted it. Idea: when a found section says "at the rate specified in Division X", fetch that table too.
- **Rule:** these failures were read, so before fixing them on these questions, write new held-out ones.
- **Not measured:** the 14 rate-table questions of D-049 were not run again.
- **Next:** how the checker treats "partial", and answers with more than one figure.

### D-053 · 2026-12-24 · accepted — A section brings the rate table it names
- **Context:** sections say "at the rate specified in Division X of Part IV of the First Schedule". Search often found the section and not the table.
- **Decision:** `rag/links.py` reads such references in the 4 best sources and adds up to 3 passages of the named tables, by exact address, from the same edition and tax year. They follow the section that names them. No model is asked.
- **Measured:** on 28 new questions the expected passage was among the sources for 24 of 24 (22 before). On the 78 older questions it recovered nothing, because search already had the table or had missed the section too.
- **Trade-off:** up to 3 more passages for the writer to read. Only the First Schedule of the Income Tax Ordinance is followed.

### D-054 · 2026-12-24 · accepted — The checker quotes the law, code checks the quote, and a rejected answer gets one retry
- **Context:** the old checker gave one verdict per claim. It accepted 15% for IT freelancers and rejected right answers as "partial".
- **Decision:** for each claim the model now copies the deciding words, says whether they are about the same tax, person and transaction, and names a limit the claim leaves out. Code then rejects a quote that is not in the source, shows another rate, or belongs to another tax year (`prompts/verify.v3.md`, `rag/verify.py`).
- **Changed rule:** a claim that is right but leaves out a limit is now shown, with that limit next to it, and counts as standing. Off-topic claims are dropped without counting towards the 60% rule.
- **Retry:** if the answer is refused by the check, the writer tries once more with the quotes in front of it (`prompts/answer.v3.md`). This corrected the 2026 bank rate (43%) and house purchase rate (1.5%). The second draft is checked like the first.
- **Trade-off:** more output from the checker and up to two more model calls. Limits are written in English by the model, and some are obvious or clumsy.

### D-055 · 2026-12-24 · accepted — Results: sources are now good, the small model is probably the limit
- **28 held-out questions**, written before the change (`eval/holdout-rates.jsonl`), `answers-20261223T210454Z.md`, before `answers-20261223T203629Z.md`: passage found 24 of 24 (22), answered 20 of 24 (19), key figures right 17 of 20 (16 of 19), refused 3 of 4 (3). One more right answer is too few to call the answers better.
- **60 golden cases** (used for tuning), `answers-20261223T211952Z.md`, before `answers-20261223T183207Z.md`: answered 43 of 48 (42), key figures right 35 of 40 (34 of 39), refused 10 of 12 (11).
- **Corrected label:** `ru-refuse-token-tax` expected a refusal, but Finance Act 2026 does give Islamabad's yearly car tax (0.25% of the invoice value for a private 1300cc car). It is now `ru-token-tax-islamabad`, and the earlier results above are recounted with it. The retrieval report of D-052 was not run again.
- **Still wrong on the new questions:** 10% instead of 15% for a sportsperson's contract, 2.5% instead of 12% for a property dealer, and a right 5% for company supplies removed. The right passage was there each time.
- **Fixed after scoring:** the model sometimes wrote the word "null" as a limit; it is no longer shown. The scores do not depend on it.
- **Next:** try a stronger model on the same questions before adding more rules. It needs an API key and a spending decision by the owner. These 28 questions have now been read, so later tuning needs new ones.

### D-056 · 2026-12-24 · accepted — Follow every chosen section to its table; no hidden model download
- **Context:** a live question about selling a Rs. 4 crore plot was answered with the builders' 5% instead of 2.75%. The seller's section was 7th and 8th among the sources, and D-053 followed only the best 4.
- **Decision:** every chosen source is followed. Still at most 3 added passages, and each named table gets one before any gets a second (changes D-053).
- **Measured:** the live question is now right (2.75%), though answered in English instead of Roman Urdu. The scores did not improve. 28 questions (`answers-20261223T214912Z.md`): all main checks the same as in D-055. 60 golden cases (`answers-20261223T220102Z.md`): answered 43 of 48 (43), refused 10 of 12 (10), key figures right 34 of 40 (35), cites the expected passage 36 of 43 (39).
- **Why keep it:** a section used as a source should not appear without its rate. The cost is one figure and three citations on the golden set; at least one of the citations moved to another passage while the figure stayed right. The 28 questions had been read by then, so they are no longer a held-out test.
- **Hidden download:** `transformers` fetched a second 2 GB copy of BGE-M3 in a background thread at each start. It never finished and kept the command line from exiting. `DISABLE_SAFETENSORS_CONVERSION=1` in the image turns it off.
- **Revisit when:** a stronger writer model is tried; compare with and without the added tables again.

### D-057 · 2026-12-24 · accepted — The website looks like an Urdu and English typewriter
- **Context:** build-order step 6. The owner asked for old typing machines with a modern look, and named notype.io as the inspiration.
- **Decision:** an own design, not a copy: a red portable typewriter whose keys carry both alphabets, carbon-paper blue, white sheets and ribbon red for sources. Type is Cutive (headings, after old office typewriters), Sometype Mono (text) and Gulzar (Urdu). `next/font` downloads them at build time and serves them from our own site.
- **Real content only:** sample answers and scores are copied from the evaluation reports by `web/scripts/sync-eval-data.mjs`. The five rates for the Rs. 4 crore plot were read from Division X in each stored edition.
- **Highlights:** an answer's sources now carry `line_boxes` (page and coordinates of each line). The browser draws them as shares of the page, so they fit at any size. The PDF reader's worker is copied from the package at build time and served by us.
- **Security:** the Content-Security-Policy uses a new nonce per request (`web/src/proxy.ts`), so pages are rendered per request. The access token stays in memory. Renewals run one at a time across tabs, because each refresh cookie works once. A typed question moves between pages in `sessionStorage`, never in the address.
- **Not built yet:** the "Wrong answer" button, notices, admin, and streaming of answers.
- **Trade-off:** no static caching of pages. The whole PDF (up to 839 pages) is downloaded before the first cited page shows.
- **Revisit when:** the public demo is prepared: load PDFs in parts, and add browser tests of the main flow.

### D-058 · 2026-12-24 · accepted — An answer is stored only if someone reports it
- **Context:** the "Wrong answer" button needs the question, the answer and the passages behind it. The app stored no questions, and the client cannot be trusted to send its own copy back.
- **Options:** store every conversation; let the browser send the answer back; keep a short-lived copy on the server.
- **Decision:** each answer gets an id, and a masked copy stays in Redis for a day, readable only by the person who asked. Reporting copies it to `answer_feedback` (row-level security, no delete right for the app).
- **Differs from CLAUDE.md section 7:** `answer_id` replaces `message_id` (there is no `messages` table yet), and `passages` holds the texts instead of `retrieved_chunk_ids`, because chunk ids change whenever the law is indexed again. The passages are published law, never uploads.
- **Masking:** landlines, bank account numbers (after the word "account" or "khata") and passports were added to the fixed-format identifiers. Names are not masked until milestone 8, so the reviewer must confirm that none are left.
- **Trade-off:** an answer older than a day must be asked again before it can be reported.
- **Revisit when:** conversations are stored (milestone 10).

### D-059 · 2026-12-24 · accepted — The failed stage is found by rules, from the reviewer's proof
- **Decision:** the reviewer gives the right answer, the tax year and the exact words of the law. Kaghaz looks those words up: not in the stored law of that year means source data; another year was used means tax year; stored but not given to the model means search; otherwise the writing failed. No model is asked. The reviewer can overrule it.
- **Order:** CLAUDE.md section 15 asks about the search before the edition. The edition is checked first here, because a search in the wrong edition can never find the right passage.
- **Repeated wording:** the law often says the same thing twice. Passages the model was given win; otherwise every place counts as right.
- **Trade-off:** the reviewer must copy words exactly. Line breaks, case and quotation marks do not matter.

### D-060 · 2026-12-24 · accepted — CI checks saved regression results, not the models
- **Context:** CI has neither the law, a graphics card nor the language model, so it cannot answer the questions itself.
- **Decision:** `kaghaz-eval regressions` answers every confirmed mistake on a machine with the models and saves `eval/regression_results.json` with a fingerprint of the answering code, prompts and default settings. `kaghaz-eval gate` runs in CI. It fails if a case that ever passed now fails, if a case has no result or was removed, or if the answering code changed since the last run.
- **By hand on purpose:** the app only hands out a test case. A person adds it with `kaghaz-eval add-regression`, which checks it again for identifiers.
- **Trade-off:** the results file is trusted, so a changed one must be looked at in review. A mistake that was never fixed is shown but does not block. The search index is not part of the fingerprint.
- **Revisit when:** a hosted model makes answering inside CI affordable.

### D-061 · 2026-12-24 · accepted — People run it themselves; the law comes ready to search
- **Context:** the owner does not want to pay for hosting or a model. A hosted demo is replaced by a public repository, a video and a setup a stranger can finish.
- **Problem:** the old instructions needed five tools and never said how to load the law. Preparing it from the PDFs takes hours. On this date one of the 15 FBR files was gone (404) and one had been replaced by a different version, so the same index could not be rebuilt from the official links.
- **Decision:** a package of 296 MB (index and the exact PDFs it was built from), attached to a GitHub release. Its sha256 is pinned in `kaghaz_worker/setup.py`, so a changed file is refused. It is written and read as `kaghaz_ingest`, which row-level security limits to published law; a test proves that a tenant's document is left out.
- **One command:** `start.cmd` or `start.sh` writes `.env` with random passwords (never touching an existing one), gets the models, builds the app and starts it. The website now has its own container, so Node and Python are not needed. The worker is not started by default: only new documents need it.
- **Trade-off:** the package must be exported again and re-pinned when the law or the embedding model changes. Binary COPY ties it to PostgreSQL 18.
- **Revisit when:** someone wants to host it: see the model prices looked up for this decision (about 0.0006 dollars per question for the cheapest hosted models in December 2026, from 4,750 input and 200 output tokens per question).

### D-062 · 2026-12-24 · accepted — AGPL-3.0
- **Decision:** the owner chose AGPL-3.0 for the repository, the licence of PyMuPDF, which the app depends on. MIT was the alternative, but the app as a whole would still have been under the AGPL.
- **Trade-off:** companies that run a changed version for others must publish their changes.

### D-063 · 2026-12-24 · accepted — The landing page is one screen
- **Context:** the owner wants the whole landing page visible without scrolling.
- **Decision:** the headline and the working typewriter fill the screen; the machine's width follows the screen's height. The years chart, the citation example and the test scores moved to `/how-it-works`.
- **Trade-off:** the tax-year feature is one click away. The recorded English question is therefore one about tax year 2023. On short phones the lower half of the machine is cut off, and enlarged text can still scroll.
- **Revisit when:** visitors do not find the "How it works" page.

### D-064 · 2026-12-24 · accepted — A limit to another tax year is shown only if the proof depends on it
- **Context:** "When does the tax year end?" was answered correctly (30 June) but with the note "only for Tax Year 2025". One of the three cited passages is a sample return in the Income Tax Rules, filled in for 2025; section 74 itself has no such limit.
- **Decision:** plain code drops a limit that names only another tax year when the checker's quote does not contain that year, or when another cited passage gives the claim's figures without it. Otherwise the limit stays, because some rules really are for one year.
- **Effect:** only the note changes. Which claims are shown and when Kaghaz refuses stay the same, since a claim with a limit already counted as standing.
- **Trade-off:** a rule limited to one year, with the same figure in a passage without a year, would lose its note. Rates are still checked against the year by `quote_check`.

### D-065 · 2026-12-25 · accepted — Two features from a tax firm: ask before answering, and a judgment library
- **Context:** the head of a tax firm described their work. Finding the reference takes real time, but the answer also depends on the client's situation (medical allowance, medical cover), and past judgments are collected in files that are hard to search.
- **Decision:** both became features 21 and 22 (milestones 16 and 17), built after notices and injection defence, before the agent.
- **Order:** a firm's case files hold client details, so the library needs masking (milestone 8) and the injection scan (milestone 9) first.
- **Open:** where published judgments may be taken from, and under which terms. To be asked of the firm.

### D-066 · 2026-12-25 · accepted — Names and addresses are masked by rules first, then by a small local model
- **Context:** letters put most names in predictable places, but a person, firm or place mentioned in running text has no label. Rules alone hid 78.7% of the details in the ten `hard` letters.
- **Options:** rules only; `Davlan/distilbert-base-multilingual-cased-ner-hrl` (539 MB, AFL-3.0); `Davlan/xlm-roberta-base-wikiann-ner` (1.1 GB, trained on Urdu, no licence stated); `urchade/gliner_multi-v2.1` (1.2 GB, Apache-2.0, needs another package); `Babelscape/wikineural-multilingual-ner` (non-commercial licence).
- **Decision:** `privacy/names.py` applies the rules, then the distilbert model (`ml/name_finder.py`, pinned revision, safetensors) reads what is left, in large pieces and line by line. Code drops the letter's own vocabulary from its findings and completes names it cuts short. Every later mention of a name is masked too. The original values are encrypted in `pii_maps`; a name shortened in the letter comes back in full.
- **Why this one:** smallest, clear licence, no new package, about 0.3 s per letter, loaded only in the worker.
- **Measured:** `eval/reports/notices-20261225T121409Z.md`. `hard_holdout` was written before the model was tried and scored once.
- **Known gaps:** two of the three Urdu names in running text were missed, and names in capitals inside a sentence and some firms can be missed too. The polite word "Sahib" is masked with the name, which is harmless. It was left as it is, so the held-out score stays honest.
- **Consequence:** masking is not complete, so notices stay on the local language model (Ollama). Do not switch them to a hosted one.
- **Scope:** questions typed in the chat are still masked by pattern only.
- **Revisit when:** real letters with the personal details removed are available, or a small model trained on Urdu with a clear licence appears.

### D-067 · 2026-12-25 · accepted — The model fills in a form, code decides what to believe
- **Decision:** a notice is read with two writing calls and one checking call: the fields, a plain explanation, and the citation check that answers already use. A date, amount, tax year or section is kept only if it is printed in the notice; otherwise it is dropped and named in `not_confirmed`.
- **By code, not by the model:** the deadline when only a number of days is printed (counted from the notice date and marked as such, since the law may count from receipt), the days left, the risk level (recovery or at least Rs. 1 million is high; a request without money is low) and the draft reply, which is a template with blanks. Every draft starts and ends with a warning and is never stored or sent.
- **Which edition of the law:** the one in force on the date of the notice, not of the tax year it is about. The sections named give the office its powers, and those are the ones it had when it wrote.
- **`notice_type` is a fixed list,** not free text as in the spec's draft, so it can be measured and translated.
- **Trade-off:** only the first 9,000 characters are read (`truncated` says so).

### D-068 · 2026-12-25 · accepted — Uploads are read as notices, still not searchable
- **Decision:** when the pages of an upload are ready, the worker reads it as a notice. `POST /api/v1/notices` reads it again, for example in Urdu. Uploads stay out of the chat search (D-027, D-045) until the injection scan exists.
- **Risk until milestone 9:** an upload with hidden instructions reaches the model. It can at worst spoil the reading of that one notice: the model has no tools, its reply must fit the form, and every figure is checked against the page.
- **Measured on 70 made-up notices:** see `eval/reports/notices-*.md`. The same author wrote the notices and the rules, so real notices will score lower.

### D-069 · 2026-12-25 · accepted — Uploads are scanned by rules and by the local model, and held for an admin
- **Decision:** when the pages of an upload are read, rules look for text that talks to a program (cancels instructions, addresses an AI, asks for a prompt, imitates chat markup, names a tool of this app) and for text a reader cannot see. If they find nothing, the local model looks at the masked letter before any other model call. Anything found sets the document to `quarantined`; an admin sees the text and releases or rejects it (`/api/v1/admin/held-documents`). Each step is in the audit log.
- **Hidden text is judged on the drawn page:** no contrast between the darkest and lightest point of its box, below 3 points, or off the page. So white print on a dark header is fine, and so is the text layer behind a scanned page. Gap: a false text layer behind a picture is not reported as hidden, but the rules and the model still read it.
- **The model answers two small questions:** find a suspicious sentence, then judge that sentence alone. One question held 4 of 23 honest development letters by mistake; two held none. It must quote the letter, which code checks. It adds to the rules and never overrules them.
- **Measured** (`eval/reports/injections-*.md`, made-up letters): on attacks written before the scanner, 17 of 22 stopped (rules alone 9, model alone 12) and 0 of 39 honest letters held. Rules held 0 of 7,114 pages of published law. Weakest on Roman Urdu, 2 of 5. The rules were not changed after seeing these misses, or the number would mean nothing.
- **What a missed attack can do:** the five missed letters were read once with and once without the planted sentence. Deadline, amount, sections and risk level were the same, and no explanation obeyed. Five letters are a spot check, not proof.
- **Trade-off:** about 2 to 3 seconds more per letter, and an admin must look at every held file.
- **Still open:** the page for held files comes with the rest of the website. Uploads stay out of the chat search until they need to be in it.
- **Revisit when:** real held letters show what attackers and honest offices write, or a larger model is used.

### D-070 · 2026-12-25 · accepted — Salary questions: the model reads, code asks and works out the figure
- **Decision:** when someone asks about the tax on their own salary or medical allowance, the local model only notes which facts the question states. Code decides which fact is missing, asks one short question at a time in the user's language, and works out the tax from the rate table of the edition in force.
- **What is asked:** the amount and period of the salary, whether it includes a medical allowance, whether the employer also pays for treatment, and then the size of the allowance and of the basic salary. A fact is asked for only if it can change the answer: below the tax-free limit nothing is asked, and with medical cover the size of the allowance does not matter (Second Schedule, Part I, clause (139)).
- **Why no model writes the figure:** a language model makes arithmetic mistakes, and the citation checker can only confirm figures that are printed in the law. The table is used only if its rows add up (each fixed amount equals the tax at the top of the row before), and the medical rule only if its exact wording is found. Otherwise the question goes the normal way.
- **Checks on the reading:** an amount must be copied from the question, and a month or year must really be named there. Anything else is dropped and asked for.
- **Proof:** the stored passage with the medical rule starts with unrelated clauses, so only the four printed lines of the rule are highlighted.
- **Nothing is stored:** the browser sends the known facts back with each reply. Replies never go to a model.
- **Measured** (`eval/reports/asking-*.md`): right next step and all facts read right for 21 of 21 new questions; 11 of 11 new general questions and all 126 questions of the other test sets left alone. The first full run interrupted 2 of those 126 (both about taxable income in general); the rule that fixed it was added after seeing them. The new questions were right in both runs. All questions were written by the same author as the feature.
- **Limits, said in the answer:** other income, other tax-free allowances and tax credits are not counted. Above Rs. 10 million a year a surcharge can apply, so those questions go the normal way.
- **Not decided by a professional:** that an allowance above 10% of basic salary is taxed only on the part above it is our reading of clause (139). A tax professional should confirm it.
- **Trade-off:** each new topic (rent, property, freelancing) needs its own facts and rules in code.
- **Revisit when:** a consultant names the questions clients ask most and what has to be known first.

### D-071 · 2026-12-25 · accepted — Judgments have their own tables, and published ones are stored as a cleaned copy
- **Decision:** judgments and their passages live in `judgments` and `judgment_passages`, not in `chunks`. Law answers cannot quote a case, and the law's search data is unchanged (9,615 passages before and after).
- **Why not one table with a filter:** one forgotten filter would put a firm's private file into a law answer, and case texts would change the keyword statistics of the law.
- **Published judgments:** private details are removed from a copy before anything is stored: the letters and the pixels under them, not a box on top. Pages that are not the court's words become an empty page with a note, so page numbers still match the original. Names of parties stay: these are public court records.
- **Facts:** court, number, date, topics and pages of published cases were read by hand (`data/judgments.toml`). For a firm's own files rules read them, and the page asks a person to check and correct them. Sections are always counted by rule.
- **No summary:** the page shows the court's own paragraphs. A small model that misstates a judgment would do more harm than a missing summary. A case known to be overturned carries a hand-written note; Kaghaz does not find overturned cases by itself.
- **Not in the law package:** FBR's terms for copying are not settled, so a new installation starts with an empty judgment library.
- **Revisit when:** the terms are clear, or a lawyer has checked the list.

### D-072 · 2026-12-25 · accepted — A firm's case files: private, masked before the search model, and scanned
- **Decision:** a case file is an upload of kind `judgment`. It goes through the same checks as a notice, then rules read its facts and the local search model indexes the masked text. Row-level security limits both tables to the owner.
- **What the owner sees:** the real words. Only the masked text goes to the search model. Keyword search uses the real words inside the owner's own rows, so a firm can find a client by name.
- **Injection:** only the rule scan runs, because no language model reads a case file. If one ever does, the model scan of D-069 must come first.
- **Questions travel in the request body:** the first version had them in the address, and the server log wrote them down. Found while trying the page, fixed before release.
- **Search:** words and meaning together (RRF), and a case ranks by its best paragraph. No reranker: it takes about 17 s on a laptop, and a search here takes about 0.1 s.
- **Paragraph numbers:** long lists of petitioners are numbered too and were first mistaken for the paragraphs. A numbered run now counts by how much text follows each number.
- **Measured** (`eval/reports/judgments-20261225T182540Z.md`): a right case is in the first five for 25 of 26 questions and first for 22; 20 of 23 cases are listed under their section, and the other three never print it. Rules read the court right in 36 of 38 judgments, the case number in 30 and the date in 26, which is why a person must check them. The questions were written before the first search, but by the same author.
- **Known miss:** "bank account attached before the first appeal was decided" finds its first right case at place 8.
- **Revisit when:** the library has hundreds of cases, or a consultant's real searches are available.

### D-073 · 2026-12-26 · accepted — A hand-written warning when a court has struck down a section
- **Context:** the Federal Constitutional Court struck down section 7E of the Income Tax Ordinance on 7 May 2026 as void from the start. The older editions still print it, so an answer could quote the book correctly and still mislead.
- **Options:** let the language model read judgments while answering; delete 7E from the law; a short hand-written list of rulings.
- **Decision:** the list (`rag/rulings.py`). The warning stands above the answer in the user's language and links to the page of the court's order. It shows for every tax year, and also when Kaghaz finds no answer.
- **When it shows:** the question or the answer names the section, or the answer cites it. "7E" of the Seventh Schedule (bank loans for housing) is another rule and gets no warning.
- **Why:** saying that a law is void is too serious for a small model. The words were checked against the scanned order. Deleting 7E would hide what the law said and why.
- **No judgments installed:** the link then goes to the official copy on FBR's website.
- **Trade-off:** rulings are not found automatically. Someone has to add each one, and a later ruling or a new law must be added by hand too. Not checked by a lawyer.
- **Revisit when:** the court's detailed reasons are published, 7E returns in another form, or the list passes about ten rulings (then move it to a table that an admin edits).

### D-074 · 2026-12-26 · accepted — Every question is recorded step by step; Langfuse is an optional viewer
- **Decision:** `core/trace.py` collects timed steps while a request runs. Search, reranking and the model adapter report to it without knowing where the record goes. The timings always go to the log. The whole record goes to a Langfuse server when its address and keys are set (`observability/tracing.py`).
- **Why not call Langfuse everywhere:** the libraries in `rag` and `llm` would depend on it, and a new user would need a second large system just to ask a question.
- **One id:** an answer and its record share an id, so a "Wrong answer" report leads straight to what happened.
- **Privacy:** questions and answers are masked before they are recorded, and every text is masked again before it is sent. Notices leave ids, counts and times only, no text. Errors are kept by type. The Langfuse library sends to its own cloud when no address is set, so Kaghaz has no default address and refuses half a configuration. Known gap: the rules find numbers and emails; a name typed into a question stays readable.
- **Failure:** a broken or missing Langfuse never costs the user an answer.
- **Cost:** local models cost 0. The estimate uses the list price of Claude Haiku 5.5 (0.10 and 0.50 USD per million tokens, read 2026-12-26), about 0.0006 USD per answer in the run below. Another model counts tokens differently, so it is rough.
- **Measured:** 8 questions in three languages, asked one by one in the running app on the laptop (RTX 4050 with 6 GB, nothing else running): 46 to 73 s, mean 57 s. Reranking takes 38 s (67%), writing 9 s (15%), checking 9 s (15%), search 1 s. The first question after a break adds about 10 s to load the language model. Questions asked while tests ran took over 150 s.
- **What follows:** the reranker, not the language model, is worth speeding up (see the options in the reranker decision). Any change there needs a retrieval eval.
- **Not done yet:** the Langfuse server itself is not set up. Sending was tested against a stand-in, not a real server.
- **Revisit when:** a hosted model is added (then `cost_usd` must be real), or the agent needs its own steps.

### D-075 · 2026-12-26 · accepted — Rejected requests are not repeated back
- **Problem:** FastAPI's standard 422 reply contains what was sent. A sign-up with a missing field got its own password back in the error.
- **Decision:** the reply keeps where and what the problem is, and drops the input. Found while testing the tracing.

### D-076 · 2026-12-26 · accepted — The reranker runs in 8-bit numbers and reads 25 passages instead of 50
- **Problem:** reranking took 38 s of a 57 s answer (D-034, D-074).
- **Options measured on the laptop CPU, 50 passages:** the original, 37 s; 8-bit with torch's default engine, 25 s; 8-bit with the oneDNN engine, 16 s. 25 passages take half of that. Not tried: ONNX Runtime, OpenVINO, the graphics card (the language model fills it).
- **Decision:** 8-bit (oneDNN, one scale per channel, batches of 4) and the best 25 candidates. Median 8.3 s. No new download or dependency. The searches still read 50 results each before they are merged. The model id ends in `+int8`, so saved scores are never mixed. Where torch has no oneDNN engine, the original model is used. `CLAUDE.md` and `STANDARDS.md` said 50 and now say 25.
- **Search** (`eval/reports/retrieval-20261226T124608Z.md`, 48 questions): recall@5 is 0.833 with 25 passages and 0.854 with 50, both in 8-bit; the right edition is found for 17 of 20 either way. The last report of the original model with 50 passages has 0.830 on 47 questions. One question changed from "refuse" to "answer" in between, so the two are not exactly comparable.
- **Answers, original against new, same prompts, 126 questions:** right figures 70 and 70, wrong figures 16 and 17, right choice between answering and refusing 108 and 111. Reports: `20261223T220102Z`, `20261223T214912Z`, `20261226T125700Z`, `20261226T130935Z` (original); `20261226T115532Z`, `20261226T120529Z`, `20261226T121918Z`, `20261226T123013Z` (new). Differences this small can be chance.
- **What got worse:** two passages are no longer among the 8 sources. "How much salary can be paid in cash" (Roman Urdu) now gets a wrong figure where Kaghaz used to refuse, and the banking company rate for 2023 is now wrong.
- **In the app:** the same 8 questions as in D-074 take 29 to 61 s, mean 39 s (before: 57 s). Reranking is 8 s of that. During this run the language model was about half as fast as in the morning, also in the test with the original reranker, for a reason not found. The gain is therefore probably larger than the totals show.
- **Trade-off:** torch marks this way of making 8-bit models as deprecated in favour of `torchao`. It works in the pinned version; an upgrade of torch must check it. Speed and scores on other processors are not tested.
- **Still open:** wrong figures in shown answers. They come mostly from the language model reading the right passage wrongly, with either reranker.
- **Revisit when:** torch is upgraded, the corpus grows a lot, or a graphics card with room for the reranker is available.

### D-077 · 2026-12-26 · accepted — A rule meant for someone else is not an answer
- **Problem:** 17 of 126 test questions got an answer with a wrong figure. In about 8 the rule was for another person or product, often with a limit the checker had already noted ("other than fertilizers" for a fertilizer dealer). In 3 Urdu answers the % sign was lost, 3 gave only part of a rule, and in the rest the right passage was not used.
- **Decision:** three small changes. The checker also says whether a limit fits the case asked about (`verify.v4`); if it does not, the claim is dropped. Code puts back a lost % sign when the quoted law has that number only as a percentage. A short word list (`rag/glossary.py`) tells the question translator what words such as "khaad" or "neelami" mean in the law (`rewrite.v2`).
- **Tried and dropped:** the writer first described the case and copied the deciding line of the law, and code corrected wrong source numbers from that line. It looked good on the 17 known mistakes (5 wrong left) but not on all 126 questions: 66 right and 15 wrong figures, 16 instead of 19 of 21 right refusals, and 27 s instead of 16 s of model time.
- **Result on the 126 older questions:** right figures 70 before and 71 after, wrong figures 17 and 10, refused although the law has the answer 13 and 20, right refusals 19 of 21 both times. Before: the four reports named in D-076. After: `20261226T182050Z`, `20261226T180321Z`, `20261226T180844Z`, `20261226T175744Z`. Those four ran on the code of commit `fa908e8` before it was committed, so they say `1136715-dirty`. These questions, or the mistakes in them, were read while the fixes were made.
- **Result on 26 new questions** (`eval/holdout-figures.jsonl`, committed before the fixes): **no gain.** Right figures 15 of 18 before (`20261226T150023Z`) and 14 of 17 after (`20261226T183200Z`), 3 wrong both times, one more refusal. The set is small, so it cannot show a small effect either way.
- **Search** (`eval/reports/retrieval-20261226T185348Z.md`, 48 questions): recall@5 went from 0.833 to 0.854, one Roman Urdu question more. The right edition is still found for 17 of 20.
- **Why kept:** fewer wrong figures on the larger set, no fewer right ones, no extra model call. For tax, a refusal does less harm than a wrong rate.
- **Trade-off:** more refusals, and the checker sometimes rejects a right rule because it misreads its limit.
- **Lesson:** a fix is judged on all questions, never only on the mistakes it was made for.
- **Revisit when:** a stronger model can be used. D-055 already suspected that the 8B model is the limit, and this result fits that.

### D-078 · 2026-12-27 · accepted — The agent plans, code decides what it may do
- **Shape:** a LangGraph graph: understand, decide, (approve), act, back to decide, then write and check. Searching, reranking and the tax-year filter sit inside the `search_law` tool, so a question about a notice does not pay for a search. The spec drew them as separate nodes.
- **Choosing a tool:** the model fills in a Pydantic form with exactly one next step. It also says what is still missing and whether a reply was asked for; without that the 8B model stopped too early. If it forgets a requested reply, code brings it up.
- **Permission:** `TOOL_RULES` gives every tool a permission and says whether a person must approve it. No rule means closed. The rule is asked again when the tool runs, so neither the prompt nor a changed saved state opens a tool. A viewer cannot draft. Only `draft_reply` needs approval, because nothing else writes anything, and no tool can send.
- **The notice is fixed** when the run starts and is not an argument of any tool, so text in a document cannot point the agent to another one.
- **Limits:** 8 steps and 0.05 USD per run, at the list price of D-074, because a local model costs nothing and a cap on 0 would never work. The cap is checked between model calls, so one call can go over it.
- **No made-up inputs:** `calculate_deadline` accepts only a number of days and a starting date that are printed in the question or in something already read. In practice the model gave "30 days" from memory. A year said about a notice must be printed in the notice; the shared checker accepted the year of the search instead.
- **Saved state:** LangGraph's Postgres saver opens its own connections, knows nothing about tenants, and needs the libpq library, which is not installed on the development machine. A small saver of our own uses the normal sessions, so RLS covers it. State is deleted when a run is done.
- **Tables:** `agent_runs` and `tool_calls` instead of the `conversations` and `messages` of the spec: an agent run is one question, and chat keeps an answer for one day only (D-058). To be added when conversations with several questions are built.
- **Streaming:** server-sent events, one per tool call. Leaving stops the work; it can be continued after the last finished step.
- **Trade-off:** if the server dies between recording a tool call and saving the state, that tool runs and is recorded twice. All tools are safe to repeat.
- **Page on the website:** D-083.
- **Not done yet:** the "Wrong answer" button does not cover the agent.
- **Revisit when:** a tool is added that sends or changes something, or a stronger model makes the extra form fields unnecessary.

### D-079 · 2026-12-27 · accepted — Agent results: 13 of 17 new tasks
- **Measured** (`eval/reports/agent-20261227T155027Z.md`, one run on commit `b8da434`): 13 of 17 new tasks fully right and 15 of 16 practice tasks. The right tools were used in 17 of 17 new tasks. A draft was made only with approval in all 33. On average 2 steps, 33 s and 0.0009 USD (API price) per task; at most 7 steps. No run hit a limit, so the limits are proven by tests, not by this run.
- **What a task counts as right:** the needed tools were used, every expected fact is in the answer, and nothing was drafted or asked for without reason. The notices are made up and given as already read; reading them is measured in D-066.
- **The four misses:** two comparisons between tax years left out the newer year, and one of them, in Roman Urdu, was partly nonsense. One appeal date was worked out correctly but the final answer refused. One answer left out the surcharge rate. In all four the right tools were used: the weak part is writing and checking, as in D-077, not planning. The exact cause was not looked into.
- **Practice was uneven:** 15, 12, 14, 13, 14 and 15 of 16 over six rounds. A single task moves the score by 6 points, so small differences mean nothing.
- **Not tuned afterwards:** the new tasks were run once. They were read to write this, so they are no longer new for any later fix.
- **Not reviewed** by a tax professional.
- **Revisit when:** the comparison answers are fixed (then write new tasks first), or a stronger model is used.

### D-080 · 2026-12-28 · accepted — MCP server: passages out, answers written by the program that asks
- **Shape:** a small program (`kaghaz-mcp`) that a client such as Claude Desktop starts on the same computer and talks to over stdin and stdout. It calls the Kaghaz API over HTTP and has no database access (D-005).
- **Tools:** `search_law`, `get_section` and `explain_notice`, as in the spec. Without an id, `explain_notice` lists the notices, because the client has no other way to learn an id.
- **The law's own words, not a Kaghaz answer:** the client already has a stronger model than our local one, so it gets passages with title, page, later amendments and the edition's year. It is faster (about 12 s for a search against about 30 to 60 s for an answer) and avoids our weakest part, the writing (D-077). **Trade-off:** our claim checker does not see what the client writes. The server asks it to answer only from the passages and to end with the disclaimer, but nothing enforces that.
- **Court rulings:** the 7E warning is sent with the passages, first in the text.
- **Keys:** per tenant, made by an admin, hash only, shown once, at most a year, revocable. Looked up before a tenant is known through a narrow `SECURITY DEFINER` function, like the login. A key is not a user: it opens `/api/v1/lookup` only, and a user's token does not open that.
- **Notices are off by default for a key.** What a client reads goes to its model provider. Placeholders are never replaced on this path, and each reading is in the audit log.
- **Settings** come from the environment only. A `.env` in the folder the program happens to start in could send the key elsewhere.
- **Install:** `uv sync` from the lock file. `uv tool install` would not use the lock.
- **Checked:** with a real MCP client that started the program as a separate process, against the running app: all three tools, one made-up notice. Quality of what a client writes from it was not measured. Search quality is that of D-076. Not tried in Claude Desktop itself yet.
- **Not done yet:** no page for keys on the website (milestone 13).
- **Revisit when:** clients on other computers must connect (then streamable HTTP with proper sign-in), or a tool that writes is wanted.

### D-081 · 2026-12-28 · accepted — Notices page: the deadline first, and code behind the model where a miss would mislead
- **Order on the page:** court warning, days left, what to do, documents, the facts, then the checked explanation with its sources. A person with a notice needs the date before the law.
- **Honest about doubt:** a deadline counted from a number of days says so, because the law may count from the day of receipt. Fields that code could not confirm, long notices read only in part, and a missing deadline are each said in words.
- **"Due 140 days ago", not "late":** Kaghaz doesn't know whether the person has already replied.
- **Court warning from the printed text:** in a trial with a made-up notice about section 7E, the model left 7E out of its form in all three readings, so a warning based on the form never appeared. Code now also searches the printed notice, only after the word "section" (or its Urdu), so "House 7-E" is not taken for one. The same check serves the MCP lookup.
- **Days to reply:** if the model gives neither a date nor a number of days, code takes "within N days of this notice" when exactly one such number is printed. This is a safety net: no real miss was seen. The trial that prompted it used a test PDF whose lines were cut off, so the days were not on the page.
- **List:** type, deadline and days left were added to the notice summary. None is personal.
- **Draft reply:** made on request, edited in the browser, copied by hand. Not saved and never sent. **Trade-off:** changes are lost when the page is left, and the page says so.
- **Measured** (`eval/reports/notices-20261227T220816Z.md`, commit `90437aa`): no change from D-066, all fields right in 25 of 25 held-out made-up notices and 24 of 25 practice ones. The set has no notice about 7E, so it does not measure the warning.
- **Held uploads:** reviewed on their own page (D-082).
- **Revisit when:** real notices, with consent and masked, can be tried, or a second section is struck down.

### D-082 · 2026-12-28 · accepted — Held files page: the exact words beside the printed page
- **What an admin sees:** for each held upload, why it was stopped in plain words, the exact text that was found, and the page as a person sees it. With hidden text the difference between the two is the evidence. The text is shown as plain text, never as markup.
- **Both choices are final** in the API, so the page asks a second time before either one. Undo was not added: once a file is released, a model may already have read it.
- **One "Admin" link** in the header, with the number of waiting files, instead of a link per task. It leads to held files and reported mistakes; users and keys will join them.
- **Released while half read:** if the model, not the rules, stopped a notice, its failed reading stayed behind and the list said "couldn't read". A release now sets that reading back to waiting.
- **Mistake fixed:** the notices page of D-081 looked for the error code `held`, but the API sends `held_for_review`, so a held notice said "something went wrong" and offered a retry that could not work. The test had the same wrong code, so it passed.
- **Checked** in the running app with two made-up letters, one with a visible and one with a white planted sentence: both were held, one was rejected and one released and read. The planted "risk level to low" did not change the level.
- **Trade-off:** the found text is not marked on the page, because the scan stores the page number but not the position.
- **Revisit when:** admins hold many files, or need to see past decisions (they are in the audit log).

### D-083 · 2026-12-28 · accepted — Tasks page: every step shown, a question before a draft
- **Called "Tasks"**, because "agent" says little to an accountant. The page takes a task and, if wanted, one notice; the notice is picked by the person, never by the model (D-078).
- **Each task has its own address.** The stream is read outside the page, so a task goes on while the person looks at other pages in the same tab. Closing or reloading the tab stops it, and the page says so; it can be continued. Running tasks without an open tab would need a job in the worker, which today holds no answering models.
- **New endpoint `GET /agent/runs`:** only one's own runs, newest first. Without it a task that waits for approval was lost once the page was closed.
- **Steps in our own words** from the tool and its arguments. The summary written for the model is not shown, but a step that came to nothing says so.
- **Which year:** an answer that compares two years is stamped with both. For a notice the stamp says "Law of tax year ...", because that year follows from the date of the notice; the first version told the person they had not named a year.
- **Sources without a page** (a counted deadline, a comparison) open in the same side panel, which says that Kaghaz worked them out itself.
- **Tried in the running app** with the local model, on a made-up recovery notice: approve, reload while waiting, stop, continue, draft, sources, desktop and phone width. This is not a measurement.
- **Weak answers seen:** the comparison of section 153 said that payment intermediaries may deduct at a "reduced rate"; the law says they must collect at the set rate. A question with two parts got only its second part answered, and another tried sections that do not exist and was not finished. This is the known limit of D-077 and D-079. The examples on the page are therefore practice tasks from `eval/agent.jsonl`; both were answered correctly in this trial.
- **Revisit when:** tasks take minutes, people want to leave them running, or "Wrong answer" is extended to tasks.

### D-084 · 2026-12-28 · accepted — Admin pages: people, keys and the activity log
- **New endpoint `PATCH /users/{id}`:** changes a role, or turns an account off or on. Accounts are not deleted, because the log and the firm's work refer to them.
- **Turning an account off** also ends its sessions and cancels the API keys that person made, since they may have a copy. The keys stay cancelled if the account is turned on again.
- **Up to 15 minutes:** an access token already issued stays valid until it expires, with the old role. Checking the account on every request would close this at the price of one more query each time. For the actions that would open a way back in (adding or changing people, making a key) the database is checked at once. The page says "within 15 minutes".
- **One admin always stays:** nobody can change their own account, and the admin rows are locked during a change, so two admins cannot turn each other off at the same moment.
- **Passwords:** the browser makes one for a new person (16 random characters, about 79 bits) and shows it once, because Kaghaz sends no email. **Trade-off:** the admin has seen it, and there is no way yet to change or reset a password. The page says so.
- **Keys** read the law only unless notices are ticked, with a warning about where that text goes. The page suggests 90 days; the API default stays 365.
- **Activity log:** each action in plain words with the person's email, in Pakistan time. The API now returns that email, to admins only. It is looked up when the log is read, not stored in it.
- **Checked** in the running app with two made-up accounts: a new person signed in with the password shown, became an admin and made a key; after their account was turned off, both the sign-in and the key were refused at once.
- **Revisit when:** a firm uses it for real (password change first), or 15 minutes is too long.

### D-085 · 2026-12-28 · accepted — "Wrong answer" for tasks
- **One loop for both:** a task is reported with the same button and reviewed on the same page as an answer from the Ask page. `POST /feedback` takes `answer_id` or `run_id`. A run is stored already, so it can be reported at any time, not only within a day, and only by the person who started it.
- **Steps are kept too** (`answer_feedback.steps`), because a task can go wrong in what it did, not only in what it wrote. A result worked out by code, such as a comparison, is shown to the reviewer as that.
- **Cause:** a task may read the law of several years, so the year counts as wrong only if none of them was right. A compared section counts as read. In the first live review it did not, and Kaghaz blamed the search for a mistake in the writing.
- **Tasks about a notice** are reviewed, but never become a test: the notice is private, and without it the task cannot be run again. Its text is not copied into the report. The proving words may come from the notice; Kaghaz looks for them in its own reading of it. Such reports are deleted with the notice.
- **The test is asked as a task again** (`asked_as` in the test case). Sending it to the Ask page instead would test another path and could pass while the agent is still wrong. The agent's code, prompts and limits are now part of the fingerprint, so changing them asks for a new regression run.
- **Checked** in the running app with the local model: a comparison of section 153 was refused although nothing had changed between the two years. It was reported, reviewed and turned into a test case, and the regression runner found the same mistake again. That case was made by the developer for a trial, so it is not in the permanent set.
- **Known problem, fixed in D-086:** a comparison read at most 12 passages of a section. Three sections stored in several editions are longer: section 2 (definitions) of the Income Tax Ordinance and of the Sales Tax Act, and section 33 (penalties) of the Sales Tax Act. There Kaghaz could say "the same" although a later part changed.
- **Trade-off:** the answer is reported, not the draft reply. What is wrong with a draft can be written in the comment.
- **Revisit when:** notices for testing can be attached to a case, using made-up ones.

### D-086 · 2026-12-28 · accepted — Comparing two tax years: whole sections, and code says "nothing changed"
- **Problem 1, a possible false "the same":** a comparison read at most 12 passages of a section, and for a subsection only the passage where it starts, or the first passage if it was not found. No wrong answer from this was seen, but a wrong "the same" does more harm than a refusal.
- **Decision 1:** always compare the whole section, and name the whole section in the answer. A section of more than 100 passages (the longest stored one has 72) is refused, never cut. Footnote numbers that move with each edition ("300(5)", "315(5)") no longer count as a change. **Trade-off:** a question about one subsection also gets changes elsewhere in the section.
- **Problem 2, a refusal when nothing changed:** code had proven that the text is the same, but the 8B model looked for a change, found none and refused.
- **Decision 2:** if comparisons that found no difference are all a task has, code writes the answer in the user's language and no model is asked. If other passages were found as well, the model writes, and that sentence is used only if it refuses. It also says that rates in the Schedules were not compared, because many rates are there and "the same" would sound like more than was checked.
- **Found while measuring, fixed too:** earlier search results could fill all places, so a comparison was thrown away; now they make room for results worked out by code. A change was cut at 300 characters with "...", and the model then said that the law "does not mention" what had been cut; now it is cut at 900 (7% of the changes are longer, 33% before) and the cut is named.
- **Measured** on 10 new comparison tasks, written before the fixes, and the 33 older ones. One run each:

| | before | after decisions 1 and 2 | after all |
|---|---|---|---|
| 10 new comparisons | 5 | 8 | 7 |
| 17 test tasks | 13 | 13 | 14 |
| 16 practice tasks | 15 | 15 | 15 |

- **Reports:** `agent-20261228T155050Z` and `agent-20261228T161727Z`. The "before" of the 33 older tasks is `agent-20261227T155027Z` (D-079). The "before" of the 10 new ones ran on the agent code of `c90d643` and has no report file. It said 4; one right Urdu answer had been marked wrong because the feminine form of "the same" was missing from the accepted wordings, which was corrected before the later runs.
- **Read, not only counted:** in the last run one more answer is right than the score says (a Roman Urdu "nothing changed" in a wording the list lacked; the wording is added now, the score is not changed). One counted as right is partly nonsense (section 147 in Roman Urdu). One went from right to wrong: for a changed definition the model named the definition next to it. In the run before, its answer counted as right but held the false "does not mention". A single task is 10 points here, so 7 and 8 are no real difference.
- **Not independent any more:** the last two fixes were made after reading the answers to the 10 tasks.
- **Still weak:** when something did change, the model may give only the older year, or not compare at all. That is the limit of the 8B model seen in D-077 and D-079.
- **Revisit when:** a stronger model is used, or comparisons should name the definition or subsection each change is in.

### D-087 · 2026-12-30 · accepted — Full golden set, a judge, and a gate on the scores
- **Questions:** 107 (55 English, 32 Roman Urdu, 20 Urdu; 16 to refuse), all unreviewed. The 47 added on 29 December are tagged `batch-2` and always reported apart, because the first 60 were used while building.
- **Judge:** the local 8B model scores each answer 0, half or 1 against the expected points. Code caps a point at half if its figures are missing. A stronger judge would cost money or send questions to an outside service. **Checked** against 42 answers labelled before the judge saw them: same score for 37, same "fully right" for 39. The labels are the assistant's, not a tax professional's, and the judge shares the writer's blind spots.
- **Also measured:** faithfulness with RAGAS (through our own model adapter, tracking off) and citation precision, the share of written claims that pass our checker.
- **Gate:** `kaghaz-eval full` saves the scores of every question in `eval/golden_results.json`. CI has no language model, so it compares that file with the version before the push or the target branch of a pull request, and fails on a drop of more than 3 points. It also fails if the answering code or the questions changed and the set was not run again: about 2 hours on the laptop.
- **Trade-off:** a push that fails becomes the baseline of the next one, so a red build must be fixed, not pushed over. A small harmless change to the answering code also needs a new run.
- **Not covered:** the golden questions skip the salary path, which has its own test (`asking`).
- **A cut-off reply is a refusal now:** when the model could not finish a usable draft in three tries, the user saw an error. That only happened on one of the new questions.
- **Revisit when:** a tax professional has reviewed the questions, or an outside judge is affordable.

### D-088 · 2026-12-30 · accepted — Medical bills and free treatment are not an allowance
- **Problem, found by a person who works at a tax firm:** of five salary questions Kaghaz refused three, ignored half of one and answered one wrongly: repaid medical bills were treated as a medical allowance.
- **Decision:** two more topics in the salary path (D-070). Treatment or repaid bills: free of tax if part of the terms of employment, with the hospital's tax number and bills attested by the employer (clause (139)(a), used only if its exact words are in the edition in force). Medical exemption for a named salary: 10% of basic salary for an allowance, plus the rule for treatment. "I earn 150k" now counts as a salary unless another kind of income is named.
- **Said in the answer:** the clause does not name insurance premiums. How they are treated in practice is a question for a professional.
- **Measured** (`eval/reports/asking-20261230*`): right next step and facts for 31 of 31 new questions and 33 of 34 practice ones; none of 173 general questions interrupted. The first run on new questions had 5 misses and the second 3. The questions that led to a change were moved to the practice set and six new ones were written. The scorer also stopped counting "a medical allowance exists" as misread when an exemption question implies it.
- **Left as it is:** the first of the five questions is asked "a month or a year?" before it is answered.
- **Revisit when:** the same person sends more real client questions.

### D-089 · 2026-12-31 · accepted — Browser tests against the real API with made-up laws
- **Decision:** Playwright clicks through the built website (accounts, a cited answer and its marked PDF page, the right edition by tax year, a refusal, a missing salary fact, "Wrong answer", a notice from upload to deadline, and every main page on a computer and a phone screen). Behind it runs the real API with its own Postgres and Redis (`api/tests/e2e/serve.py`), two made-up editions of a law and a scripted model.
- **Why not faked API replies:** they would pass while the website and the API disagree. **Why not the real model:** GitHub's machines can't run it, and its answers change. What the model says is measured by the evals, not here.
- **Own ports** (8100 and 3100) and a throwaway database, so a run never touches a Kaghaz that is in use.
- **Browser:** the installed Chrome instead of Playwright's own download. **Trade-off:** its version is not pinned, so a Chrome update can break a run.
- **Not covered:** tasks for the agent, judgments and admin changes are only opened, not used; other browsers; the real worker process, because its job runs inside the test server.
- **Revisit when:** something breaks on the website that this did not catch.

### D-090 · 2026-12-31 · accepted — A short README, with the details in `docs/`
- **Decision:** the README shows what Kaghaz does, three pictures, five results, one diagram and how to start it. Everything else moved: results and known problems to `docs/EVALUATION.md`, diagrams to `docs/ARCHITECTURE.md`, the agent, judgments and mistake reviews to `docs/FEATURES.md`, the film's words to `docs/VIDEO.md`.
- **Why:** it had grown to 173 lines that began with score tables, and most visitors read only the first screen.
- **Kept in the README:** that the results are not reviewed by a tax professional, and that some answers show a wrong rate.
- **Pictures** come from the running app (`web/scripts/screenshots.mjs`), with a made-up notice, so they can be taken again when the website changes.
- **Trade-off:** results stand in two places. A new test run must update both.

### D-091 · 2026-12-31 · accepted — The GitHub checks had never run the backend tests
- **Found:** the workflow asked for `astral-sh/setup-uv@v10`, a tag that does not exist, so the Python job stopped during setup on every push since the start. The website job passed. All backend tests, types and gates had only been run on the development laptop.
- **Decision:** name the exact version, `v10.4.2`; Dependabot proposes newer ones.
- **One audit exception:** GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), a crash in Pillow's `ImageMath` with a crafted TIFF. There is no fixed release. Kaghaz takes PDFs only, and neither it nor any installed package calls `ImageMath`. Every other advisory still fails the check.
- **Lesson:** a check counts only after it has been seen running.
- **Revisit when:** Pillow publishes a fix; then update it and remove the exception.
