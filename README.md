# Kaghaz (کاغذ)

**Ask Pakistan's tax law a question in English, اردو or Roman Urdu, and see the exact lines the answer comes from.**

Kaghaz answers from the official law of the tax year you ask about, checks every claim against its source, and refuses when the law it holds doesn't cover the question. It also reads FBR notices, and hides names, addresses and ID numbers before the language model sees them. Everything runs on your own computer, free of charge.

![The Kaghaz front page: a red typewriter that has typed a tax question in Roman Urdu and its answer](docs/images/landing.png)

> General information only. Not legal or tax advice. Verify with a qualified tax advisor.

## What it does

- **The right law for the right year.** Rates change almost every year. Kaghaz stores each edition of the law and searches only the one in force.
- **Proof on the page.** Every claim has a number. Click it, and the original PDF opens with the lines marked.
- **Every mistake becomes a test.** A reported wrong answer is reviewed by a person and saved as a test that guards every later change.
- **Notices explained.** Upload an FBR notice to get its deadline, amount, what to do, and a draft reply.
- **Asks before it calculates.** Salary questions are worked out by code, after asking for any missing fact.
- **An agent with limits.** It can search, compare years and draft a reply. Code decides what it may do, and a draft needs your approval.
- **Also:** a library of court judgments, separate private data for each firm, and an MCP server so Claude can look up the law.

![A made-up notice with its deadline, amount and next steps](docs/images/notice.png)

![An answer about tax year 2024, with the printed page of the law and the cited lines marked](docs/images/answer.png)

## How well it works

107 test questions with a small local model (`qwen3:8b`), **not yet reviewed by a tax professional**:

| | Result |
|---|---|
| Right passage in the first five results | 91% (recall@5 0.912; plain vector search 0.659) |
| Fully right, of the answers it gave | 67 of 77 |
| Fully right, of all questions the law answers | 67 of 91 |
| Refused when it should | 14 of 16 |
| Right edition of the law, on tax-year questions | 23 of 26 |

**Known problem:** some answers still show a wrong rate or time limit, so do not rely on them. All results, how they were measured and what still goes wrong: [docs/EVALUATION.md](docs/EVALUATION.md).

## How it works

```mermaid
flowchart LR
    Q[Question] --> Y[Tax year and<br/>English rewrite]
    Y --> S[Keyword + vector search<br/>in that year's law]
    S --> R[Rerank]
    R --> G[Local model<br/>writes claims]
    G --> C{Is each claim<br/>in its source?}
    C -->|yes| A[Answer with<br/>marked page]
    C -->|too few| N[Refuse]
```

**Built with** Python, FastAPI, PostgreSQL with pgvector, Celery, Redis, BGE-M3 and its reranker, Ollama, LangGraph, MCP, RAGAS, Next.js and Docker. More diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Law it holds:** Income Tax Ordinance for tax years 2023 onwards, Sales Tax Act 2024 onwards, and the Customs Act, Federal Excise Act and Income Tax Rules for 2027 only.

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

## Work on the code
Also needed: [uv](https://docs.astral.sh/uv/) 0.14, Node 26 and pnpm 12. Run the start command once, then:

```bash
uv sync --all-packages        # Python workspace and developer tools
uv run pre-commit install
uv run pytest                 # needs Docker
docker compose stop web       # frees port 3000
cd web && pnpm install && pnpm dev
```

Click through the website in a real browser (needs Docker and Chrome, no models). It starts its own small server with made-up laws and a scripted model on ports 8100 and 3100, so it can run beside your Kaghaz. In `web`:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8100 pnpm build
pnpm test:e2e
```

In PowerShell, set the address first with `$env:NEXT_PUBLIC_API_URL = "http://localhost:8100"`.

New law documents go through the worker: see `data/corpus.toml` and `uv run kaghaz-corpus --help`.

Commands for the law documents:

```bash
docker compose exec worker kaghaz-corpus ask "advance tax on buying property in tax year 2024"
docker compose exec worker kaghaz-corpus search "advance tax on buying property in tax year 2024"
docker compose exec worker kaghaz-corpus index
docker compose exec worker kaghaz-corpus versions --manifest /corpus/corpus.toml
```

## Read more
- [How to use every feature](docs/GUIDE.md)
- [Test results](docs/EVALUATION.md) and [architecture](docs/ARCHITECTURE.md)
- [How the agent, court judgments and mistake reviews work](docs/FEATURES.md)
- [Design decisions](DECISIONS.md), each with its options and trade-offs
- [Threat model](docs/security/THREAT_MODEL.md) and [security policy](SECURITY.md)
- [Product spec](CLAUDE.md) and [engineering standards](STANDARDS.md)
- [Video script](docs/VIDEO.md)

## Licence
[AGPL-3.0](LICENSE), like the PDF library it uses (PyMuPDF). The law texts are published by the Federal Board of Revenue; their official links are in [data/SOURCES.md](data/SOURCES.md).
