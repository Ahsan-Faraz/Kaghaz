# Kaghaz (کاغذ)

Privacy-first, multilingual (English / اردو / Roman Urdu) document intelligence for Pakistani tax law:
answers with verified, clickable citations, tax-year-aware retrieval, notice extraction, and local PII masking.

> General information only. Not legal or tax advice. Verify with a qualified tax advisor.

**Status:** milestones 1–11, 16 and 17 done (platform and auth, ingestion, chunking, hybrid search and reranking, tax-year aware search, cited and checked answers, Roman Urdu and Urdu questions, reading notices with personal details hidden, holding uploads with planted instructions, the agent, the MCP server, asking for missing facts, court judgments). The website has a landing page, questions with highlighted sources, notices with their deadline and a draft reply, tasks for the agent with every step shown, the law library, court judgments, admin pages (held uploads, people, keys and an activity log), test results and a "Wrong answer" button with a review page. It runs on your own computer, free of charge.

Answers on 60 questions with a local 8B model, **not yet reviewed by a tax professional** ([report](eval/reports/answers-20261226T182050Z.md)). The prompts were adjusted on these same questions, so 26 new questions, written before the last fixes and not used for them, are scored apart ([report](eval/reports/answers-20261226T183200Z.md)). Many of them are traps, such as different rates for a company and for one person. Earlier sets are in [DECISIONS.md](DECISIONS.md) (D-049, D-052, D-077):

| Check | 60 questions | 26 new, mostly tax rates |
|---|---|---|
| Refused when it should | 10 of 12 | 3 of 4 |
| Answered when it should | 39 of 48 | 17 of 22 |
| Key figures right (answers with figures) | 33 of 37 | 14 of 17 |
| Cites the expected passage | 37 of 39 | 14 of 17 |
| Answer in the question's language | 41 of 41 | 17 of 18 |

**Known problem:** some shown answers still contain a wrong rate. The right passage is usually found, but the small model can still pick the wrong line in it, and the checker removes some right answers ([D-055, D-056, D-077](DECISIONS.md)). The last fixes cut wrong figures from 17 to 10 on 126 older questions, but made no difference on the 26 new ones. Do not rely on the answers.

Retrieval on 48 answerable questions, **not yet reviewed by a tax professional** ([report](eval/reports/retrieval-20261226T185348Z.md)). For questions about a tax year, only a passage from that year's edition counts:

| Strategy | recall@5 | recall@10 | MRR | nDCG@10 | Right edition (20 tax-year questions) |
|---|---|---|---|---|---|
| Vector (BGE-M3) | 0.521 | 0.625 | 0.440 | 0.476 | 6 |
| BM25 | 0.208 | 0.375 | 0.168 | 0.210 | 2 |
| Hybrid (RRF) | 0.396 | 0.562 | 0.333 | 0.376 | 6 |
| Hybrid + tax-year filter | 0.562 | 0.688 | 0.430 | 0.479 | 12 |
| + question rewriting | 0.667 | 0.833 | 0.440 | 0.525 | 13 |
| + reranker, top 25 (what the app uses) | **0.854** | **0.938** | **0.693** | **0.750** | **17** |
| + reranker, top 50 | 0.854 | 0.938 | 0.692 | 0.749 | 17 |

"Right edition" means the first top-10 result from the right section comes from the right year; not finding the section counts as wrong. recall@5 of the "top 25" row by language: English 0.846 (26 questions), Urdu 0.889 (9), Roman Urdu 0.846 (13). Reranking 25 passages takes a median of about 8 s on a laptop CPU, in 8-bit numbers ([D-076](DECISIONS.md)).

Tax years covered: Income Tax Ordinance 2023 onwards, Sales Tax Act 2024 onwards, Customs Act, Federal Excise Act and Income Tax Rules 2027 only.

Ask a question (needs [Ollama](https://ollama.com) with `ollama pull qwen3:8b`; about 30–60 s on the test laptop, most of it the language model):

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

## The agent

Give it a task on the **Tasks** page, or call `POST /api/v1/agent/runs` with a question, and a `notice_id` if it is about one of your notices. The agent picks its own steps: search the law, read a section, compare two tax years, read the notice, count a deadline, draft a reply. Each step is streamed as it happens.

Code, not the prompt, keeps it in bounds: your role decides which tools it has, it waits for your approval before it drafts a reply, it cannot send anything, and it stops after 8 steps or at a cost limit. A run that breaks off can be continued.

On 17 new tasks it got 13 fully right, **not reviewed by a tax professional** ([report](eval/reports/agent-20261227T155027Z.md)). A draft was made only with approval in all 33 tasks, new and practice. A task takes about 2 steps and 33 s on the test laptop. Comparing two tax years was improved later: 7 of 10 further tasks right, 5 before ([report](eval/reports/agent-20261228T161727Z.md)). **Known problem:** when something did change, the answer can leave out one of the years or name the wrong definition ([D-086](DECISIONS.md)).

## Use it from Claude Desktop

`kaghaz-mcp` is an [MCP](https://modelcontextprotocol.io) server: it lets Claude Desktop, Claude Code and similar programs look things up in the Kaghaz on your computer. It can only read.

| Tool | What it returns |
|---|---|
| `search_law` | Passages about a topic, in the law of a tax year, with page numbers |
| `get_section` | One section word for word, such as 122(9), as it stood in a tax year |
| `explain_notice` | The type, deadline, amount and demands of a notice you uploaded, with names and numbers hidden |

**What leaves your computer:** Claude sends what it reads to Anthropic. A key can read the law only, unless you allow notices when you make it. Hiding personal details is not perfect ([D-066](DECISIONS.md)). Claude writes these answers itself, so Kaghaz does not check them.

**Set it up** (Kaghaz must be running; needs [uv](https://docs.astral.sh/uv/)). In the project folder:

```bash
uv sync --frozen --no-dev --package kaghaz-mcp   # skip this if you already ran "uv sync --all-packages"
uv run --no-sync kaghaz-mcp new-key
```

The second command asks for your Kaghaz login and prints the settings, with your new key in them. Then:
- **Claude Desktop:** open Settings → Developer → Edit Config, add the printed text to that file, and restart Claude Desktop.
- **Claude Code:** `claude mcp add kaghaz --env KAGHAZ_MCP_API_KEY=<your key> -- <the printed command>`

Then ask, for example: *"Using Kaghaz, what was the advance tax on buying property in tax year 2024?"* An admin can make and cancel keys on the **Admin → Keys** page. Tested with a real MCP client on Windows; not yet in Claude Desktop itself.

## Every mistake becomes a test

1. Someone chooses "Wrong answer?" under an answer or a finished task. ID, phone and account numbers are hidden, then the question, the answer, the law it used and a task's steps are saved. A mistake about one of your notices is reviewed too, but makes no test, because the notice is private.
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

Then open http://localhost:3000, choose **Sign in**, open an account (it exists only on your computer) and ask a question. An answer took 29 to 61 seconds on the test laptop.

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
