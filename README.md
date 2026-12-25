# Kaghaz (کاغذ)

Privacy-first, multilingual (English / اردو / Roman Urdu) document intelligence for Pakistani tax law:
answers with verified, clickable citations, tax-year-aware retrieval, notice extraction, and local PII masking.

> General information only. Not legal or tax advice. Verify with a qualified tax advisor.

**Status:** milestones 1–7 done (platform and auth, ingestion, chunking, hybrid search and reranking, tax-year aware search, cited and checked answers, Roman Urdu and Urdu questions). The website has a landing page, questions with highlighted sources, the law library, test results and a "Wrong answer" button with a review page. It runs on your own computer, free of charge.

Answers on 60 questions with a local 8B model, **not yet reviewed by a tax professional** ([report](eval/reports/answers-20261223T220102Z.md)). The prompts were adjusted on these same questions, so 28 newer questions are scored apart; one lookup rule was changed after their results had been read ([report](eval/reports/answers-20261223T214912Z.md)). Earlier sets of new questions are in [DECISIONS.md](DECISIONS.md) (D-049, D-052):

| Check | 60 questions | 28 newer, mostly tax rates |
|---|---|---|
| Refused when it should | 10 of 12 | 3 of 4 |
| Answered when it should | 43 of 48 | 20 of 24 |
| Key figures right (answers with figures) | 34 of 40 | 17 of 20 |
| Cites the expected passage | 36 of 43 | 17 of 20 |
| Answer in the question's language | 44 of 45 | 21 of 21 |

**Known problem:** some shown answers still contain a wrong rate. The right passage is usually found, but the small model can still pick the wrong line in it, and the checker removes some right answers ([D-055, D-056](DECISIONS.md)). Do not rely on the answers.

Retrieval on 47 answerable questions, **not yet reviewed by a tax professional** ([report](eval/reports/retrieval-20261223T193250Z.md)). For questions about a tax year, only a passage from that year's edition counts:

| Strategy | recall@5 | recall@10 | MRR | nDCG@10 | Right edition (20 tax-year questions) |
|---|---|---|---|---|---|
| Vector (BGE-M3) | 0.532 | 0.638 | 0.449 | 0.487 | 6 |
| BM25 | 0.213 | 0.383 | 0.172 | 0.215 | 2 |
| Hybrid (RRF) | 0.404 | 0.574 | 0.342 | 0.385 | 6 |
| Hybrid + tax-year filter | 0.574 | 0.702 | 0.437 | 0.490 | 12 |
| + question rewriting | 0.660 | 0.830 | 0.434 | 0.520 | 13 |
| + reranker, top 20 | 0.830 | 0.894 | 0.636 | 0.697 | 15 |
| + reranker, top 50 | **0.830** | **0.936** | **0.660** | **0.725** | **17** |

"Right edition" means the first top-10 result from the right section comes from the right year; not finding the section counts as wrong. recall@5 of the last row by language: English 0.808 (26 questions), Urdu 0.889 (9), Roman Urdu 0.833 (12); before question rewriting Urdu 0.778 and Roman Urdu 0.500. Reranking takes a median of about 17 s for 20 passages and 42 s for 50 on a laptop CPU, which is too slow for live chat.

Tax years covered: Income Tax Ordinance 2023 onwards, Sales Tax Act 2024 onwards, Customs Act, Federal Excise Act and Income Tax Rules 2027 only.

Ask a question (needs [Ollama](https://ollama.com) with `ollama pull qwen3:8b`; about 40–50 s on the test laptop, most of it reranking on the CPU):

```bash
docker compose exec worker kaghaz-corpus ask "advance tax on buying property in tax year 2024"
```

or `POST /api/v1/chat/answers` with `{"question": "..."}` and an access token.

Index and search the public corpus (after ingestion):

```bash
docker compose exec worker kaghaz-corpus index
docker compose exec worker kaghaz-corpus versions --manifest /corpus/corpus.toml
docker compose exec worker kaghaz-corpus search "advance tax on buying property in tax year 2024"
```

## Court judgments

The **Judgments** page searches past tax cases by words, section, topic or court, and marks the matching paragraph on the printed page. A firm can add its own case files, which only that firm can find. Kaghaz shows the court's own words and never summarises a case.

When a court has struck down a section that the law book still prints, the answer starts with a warning and a link to the court's order. This list is kept by hand and has one entry so far: section 7E of the Income Tax Ordinance.

On 26 questions over 38 judgments a right case was among the first five for 25, **not checked by a lawyer** ([report](eval/reports/judgments-20261225T182540Z.md)). For a firm's own files the court, case number, date and topics are read automatically and must be checked: the date was right in only 26 of 38.

The published judgments are not part of the download, so a new installation starts without them. Their links are in [data/SOURCES.md](data/SOURCES.md); put the files in `data/raw/judgments/` and run `docker compose exec worker kaghaz-corpus judgments --manifest /corpus/judgments.toml`.

## Every mistake becomes a test

1. Someone chooses "Wrong answer?" under an answer. ID, phone and account numbers are hidden, then the question, the answer and the law it used are saved.
2. An admin opens **Mistakes**, enters the right answer and the words of the law that prove it. Kaghaz suggests what failed: the stored law, the tax year, the search or the writing. The admin decides.
3. **Save test case** gives a file. Add it to the permanent test set and run the set (this needs the models):

   ```
   uv run kaghaz-eval add-regression path/to/report.json
   uv run kaghaz-eval regressions
   ```

4. CI runs `kaghaz-eval gate` on every change. It fails if a fixed mistake comes back, or if the answering code changed and the set was not run again.

These cases are never counted in the scores above (DECISIONS.md D-058 to D-060).

## Repository guide
- [CLAUDE.md](CLAUDE.md) — product spec and milestones (what to build)
- [STANDARDS.md](STANDARDS.md) — engineering standards (how to build it)
- [DECISIONS.md](DECISIONS.md) — design decisions
- [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) — threat model

## Run it yourself

Everything runs on your computer. No account, API key or payment is needed.

**You need**
- [Docker Desktop](https://www.docker.com) and [Ollama](https://ollama.com), both open and running
- 24 GB of memory (the only size tested; less may be too little) and about 30 GB of free disk space
- about 12 GB of downloads the first time: the language model (5.2 GB), the search models (about 4.6 GB), the law (0.3 GB) and the app's own parts

**Start**

| Windows | macOS and Linux |
|---|---|
| `git clone https://github.com/Ahsan-Faraz/Kaghaz.git` | `git clone https://github.com/Ahsan-Faraz/Kaghaz.git` |
| `cd Kaghaz` | `cd Kaghaz` |
| `.\start.cmd` | `./start.sh` |

Then open http://localhost:3000, choose **Sign in**, open an account (it exists only on your computer) and ask a question. An answer takes about a minute on a laptop.

The command writes `.env` with random passwords, gets the models, builds the app, and loads 15 law documents that are already prepared for searching. If something stops it, such as a lost connection, run it again: it carries on where it was. Tested on Windows; the macOS and Linux script is not tested yet. On Linux, Ollama runs in a container, so you don't need to install it.

**Stop:** `docker compose stop`. **Start again:** `docker compose up -d`. **After an update** (`git pull`): run the start command again. **Remove it with all its data:** `docker compose down --volumes`, then delete the folder.

**If it doesn't start**
- *Port is already allocated:* another program uses 3000, 8000, 5432 or 6379. Close it, or set `KAGHAZ_DB_PORT` and `KAGHAZ_REDIS_PORT` in `.env` for the last two.
- *The answering model isn't running:* open Ollama, then ask again.

## Work on the code
Also needed: [uv](https://docs.astral.sh/uv/) 0.14, Node 26 and pnpm 12. Run the start command once, then:

```bash
uv sync --all-packages        # Python workspace and developer tools
uv run pre-commit install
uv run pytest                 # needs Docker
docker compose stop web       # frees port 3000
cd web && pnpm install && pnpm dev
```

New law documents go through the worker: see `data/corpus.toml` and `uv run kaghaz-corpus --help`.

## Licence
[AGPL-3.0](LICENSE), like the PDF library it uses (PyMuPDF). The law texts are published by the Federal Board of Revenue; their official links are in [data/SOURCES.md](data/SOURCES.md).
