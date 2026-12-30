# Architecture

## From a question to an answer

```mermaid
flowchart TD
    Q[Question in English, Urdu or Roman Urdu] --> S{About the asker's own salary?}
    S -->|a fact is missing| ASK[Ask one short question]
    S -->|facts complete| CALC[Code works out the tax from the law's table]
    S -->|no| Y[Read the tax year, by rules]
    Y --> R[Rewrite in English for the search]
    R --> V[Vector search]
    R --> K[Keyword search BM25]
    V --> F[Merge with RRF]
    K --> F
    F --> RR[Rerank the best 25, keep 8]
    RR --> G[Local model writes claims with sources]
    G --> C{Is each claim in its source?}
    C -->|enough are| A[Answer with links to the printed page]
    C -->|too few| N[Refuse and say what is missing]
```

- **The tax year** is a filter inside both searches, so a passage from another year is never found and then removed. Each yearly edition of a law is stored as its own version ([D-035, D-038](../DECISIONS.md)).
- **Checking a claim** takes two steps: code compares the numbers, then the model must quote the line of the law that proves the claim, and code checks that the quote is really there ([D-043, D-054](../DECISIONS.md)).
- **Highlights** work because every line of every PDF is stored with its position on the page ([D-017](../DECISIONS.md)).

## From an upload to a notice card

```mermaid
flowchart LR
    U[PDF notice] --> P[Read text, OCR for scans]
    P --> I{Planted instructions?}
    I -->|yes| H[Held for an admin]
    I -->|no| M[Hide names and numbers]
    M --> L[Local model fills in a form]
    L --> X[Code keeps only what is printed in the notice]
    X --> D[Deadline, amount, risk, draft reply]
```

The rules look for planted instructions first; the model's own check sees only the text with personal details already hidden. The hidden details are stored encrypted, and only the firm that owns the notice sees them again.

## What runs

```mermaid
flowchart LR
    B[Browser] --> W[Website<br/>Next.js]
    B --> A[API<br/>FastAPI, search models]
    C[Claude Desktop or another MCP client] --> MS[kaghaz-mcp] --> A
    A --> DB[(PostgreSQL + pgvector)]
    A --> RD[(Redis)]
    RD --> WK[Worker<br/>Celery: PDFs, OCR, embeddings]
    WK --> DB
    A --> O[Ollama<br/>qwen3:8b]
    WK --> O
```

Everything runs on one computer. Tracing with a Langfuse server is optional and has not been tried with a real server yet ([D-074](../DECISIONS.md)).

## The code

| Folder | What is in it |
|---|---|
| `api/src/kaghaz/ingest` | PDFs, OCR, splitting the law into sections, versions |
| `api/src/kaghaz/rag` | search, tax years, writing and checking answers, salary questions |
| `api/src/kaghaz/agent` | the LangGraph agent and its tools |
| `api/src/kaghaz/privacy`, `security` | hiding personal details, planted instructions, permissions, limits |
| `api/src/kaghaz/llm` | one adapter for every model call (Ollama, Anthropic, OpenAI) |
| `api/src/kaghaz/modules` | one folder per feature of the API |
| `worker` · `mcp-server` · `eval` · `web` | background jobs · MCP server · test sets and scores · website |

Higher layers may use lower ones, never the other way round. `import-linter` checks this on every change ([STANDARDS.md §2](../STANDARDS.md)).

## Keeping firms apart

Every query runs as a database role that cannot skip Row-Level Security. The firm is set at the start of each transaction, so a forgotten filter in the code still shows nothing from another firm. The law itself is shared and read-only for everyone. More in the [threat model](security/THREAT_MODEL.md).
