<p align="center"><img src="docs/logo.png" width="96" alt="TaxAssist GR logo" /></p>

# TaxAssist GR

An AI assistant for questions about Greek taxation. It answers from a knowledge base of documents (RAG)
and uses tools for every calculation, so the numbers come from code and not from the model's memory.

**Stack:** Angular 22 · TypeScript · Python 3.12 · FastAPI · PostgreSQL + pgvector · OpenAI-compatible LLM APIs ·
Docker Compose · GitHub Actions

![CI](https://github.com/michadasis/taxassist-gr/actions/workflows/ci.yml/badge.svg)

**Live demo: [taxassist-gr.vercel.app](https://taxassist-gr.vercel.app)** (Gemini Flash-Lite and Gemini Embedding 2,
read-only knowledge base)

![TaxAssist GR answering from the VAT Code, with the tool call and the sources](docs/screenshot-chat.png)

## What it does

- **Chat with streaming:** the answer appears word by word (Server-Sent Events).
- **RAG over official texts:** the Income Tax Code (law 4172/2013, codified up to law 5264/2025), the VAT Code
  (law 5144/2024), the Property Tax Code (law 5219/2025: ENFIA, inheritance, gifts, parental benefits), the
  Tax Procedure Code (law 4987/2022), the Code of Collection of Public Revenue (law 4978/2022), and AADE's 2026
  FAQs for the E1 and E3 returns and myDATAapp: about 2,000 chunks. The answer cites the chunks it used as
  `[1]`, `[2]`, shown under the message. Locally you can also upload your own PDF, Markdown or text files.
- **Hybrid search:** meaning (embeddings) and exact words (BM25 with Greek-aware tokens), merged with Reciprocal
  Rank Fusion. Keyword search needs no API, so documents are searchable before they have embeddings and search
  keeps working if the embedding API is down.
- **Tools for every amount:** income tax with the 2026 scale, its lower rates for children and young people
  (art. 15 of the Income Tax Code) and the tax reduction for salaries, pensions and farmers (art. 16, 29), the
  scale itself, inheritance / gift / parental benefit tax with the official
  scales (art. 78, 79, 98 of the Property Tax Code, the category worked out from the relationship), and VAT.
- **Fresh example questions on every visit:** the server picks random passages from the knowledge base and the
  model writes a question each passage answers, plus one calculation with random numbers.
- **Every answer shows what it cost and where it came from:** seconds and tokens under the answer (and one log
  line per answer), and each source with the law's title, its version and a link to the official PDF.
- **Conversations with their own link, saved in the browser:** the first question turns `/` into `/c/<id>`, so
  the back button returns to a new conversation and a link can be reopened or refreshed. Conversations are kept
  in the browser's localStorage (the 50 most recent; the API stays stateless) and listed in a sidebar by day, and
  each one downloads as a Markdown file with its questions, answers and source links.
- **👍 / 👎 on answers:** saved as JSON lines locally, written to the log on the read-only demo. The bad answers
  are where new evaluation cases come from.
- **An evaluation set:** 35 questions with known answers, run against the real model (see [Evaluation](#evaluation)).
- **Runs without an API key:** a fake model (`LLM_PROVIDER=fake`) makes the whole flow work offline, which is
  also what the tests use.

## Architecture

```mermaid
flowchart LR
    UI["Angular app<br/>chat · documents"] -- "POST /api/chat (SSE)" --> API["FastAPI"]
    UI -- "/api/documents" --> API
    API --> Agent["Agent loop"]
    Agent <--> LLM["LLM API<br/>(OpenAI / Azure OpenAI / Gemini / Ollama)"]
    Agent --> Tools["Tools<br/>search · income tax · VAT"]
    Tools --> Store[("PostgreSQL + pgvector<br/>or in-memory store")]
    API -- "upload: chunk + embed" --> Store
```

1. **Indexing (on upload):** file → text (`pypdf` for PDFs) → overlapping chunks → embeddings → vector store.
2. **Answering (on a question):** the agent sends the conversation and the tool descriptions to the model.
   If the model asks for a tool, the backend validates the arguments with Pydantic, runs the Python function,
   sends the result back, and loops until the model answers (at most `MAX_AGENT_STEPS` steps).

| Path | What it is |
| --- | --- |
| `backend/app/main.py` | FastAPI routes, startup, dependency wiring |
| `backend/app/agent.py` | The tool-calling loop and the system prompt |
| `backend/app/llm.py` | The only code that talks to the LLM provider (streaming, tool call assembly, embeddings) |
| `backend/app/tools/` | Tax calculations (pure functions) and the tool schemas |
| `backend/app/rag/` | Chunking, ingestion, and the two vector stores |
| `frontend/src/app/chat/` | Chat page, SSE reader, safe formatting of the answer |
| `frontend/src/app/documents/` | Upload, list and delete documents |

## Knowledge base

`backend/scripts/extract_sources.py` turns the official AADE PDFs into clean text in `backend/data/knowledge`
(joining lines cut by the PDF layout, dropping tables of contents), with the source URL on top of each file.
`backend/scripts/build_index.py` then chunks and embeds everything once and saves the result in
`backend/data/index` (vectors as float32, chunks as JSON). The server loads that index at startup instead of
calling the embedding API for hundreds of chunks, which matters on serverless platforms that start often.
The index is only used if it was built with the same embedding model and size the app is configured with.

Chunks are 2,000 characters with 250 of overlap: law articles are long, and the free Gemini tier allows
1,000 embedding requests per day per model, which a smaller chunk size (2,400 chunks) did not fit. Documents
newer than the index are still searchable by keywords (no API needed) until they are embedded, which is how the
2,000 chunks of the full knowledge base were added over several days.

Two notes are written for this project from the official texts, for things the extracted PDFs can't answer well:
`05-` holds the inheritance and gift scales of art. 79, which the gazette prints as an image of a table (its
font has no text mapping), and `06-` sums up the instalment arrangements in force on 28.11.2026: up to 72
instalments (law 5313/2026, AADE circular Ε.2060/2026), the permanent arrangement of 24 or 48, and the bill for
120 instalments, marked as a bill until it is voted.

## Decisions

- **No LangChain.** The agent loop is ~60 lines, written out so every step can be read and tested.
  LangChain or LangGraph would make sense with many tools, branching workflows or persisted agent state.
- **OpenAI-compatible API instead of one vendor's SDK.** OpenAI, Azure OpenAI (v1 endpoint), Gemini, Groq and
  Ollama all accept the same requests, so changing provider is configuration only.
- **Tools for arithmetic.** LLMs make arithmetic mistakes and invent rates. Tax maths lives in tested pure
  functions; the model only decides when to call them and explains the result.
- **A `VectorStore` Protocol with two implementations.** In-memory for development and tests, pgvector for
  persistence. The rest of the code does not know which one it uses.
- **Exact vector search.** With hundreds or thousands of chunks, comparing against all of them takes
  milliseconds and is always exact. An HNSW index (`CREATE INDEX ... USING hnsw`) is the next step for much
  larger collections.
- **Search failures don't end the chat.** If the embedding API is down or out of quota, the search tool tells
  the model, which says so to the user instead of guessing.
- **Stateless chat API.** The frontend sends the conversation with each request, so any backend instance can
  serve it.
- **Provider fields are passed back untouched.** Gemini's thinking models attach a `thought_signature` to
  every tool call and reject the next request without it. The client keeps any extra fields of a tool call
  and sends them back as they came, so the agent loop stays provider-agnostic.
- **Untrusted text stays data.** The model's answer is HTML-escaped before rendering, and the system prompt
  tells the model to ignore instructions found inside documents (prompt injection).

## Run it

### Quick start (no Docker, no API key)

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
uvicorn app.main:app --reload # http://localhost:8000/docs

# Frontend, in a second terminal
cd frontend
npm install
npm start                     # http://localhost:4200
```

It starts with the fake model and the in-memory store, and loads the demo notes in `backend/data/knowledge`.
To use a real model, copy `.env.example` to `backend/.env` and fill in a provider (a free Gemini key works).

### Everything in Docker

```bash
cp .env.example .env          # optional: without it the fake model is used
docker compose up --build     # http://localhost:8080
```

### Deploy (Vercel)

The repo deploys to Vercel as one project: the Angular build is served as static files and
`api/index.py` runs the FastAPI app as a Python function for every `/api/*` request (`vercel.json`).
Set the `LLM_*`, `CHAT_MODEL` and `EMBEDDING_MODEL` variables in the project, then `vercel deploy --prod`.

The public demo runs with `READ_ONLY=true` (no uploads or deletes, so nobody can wipe the knowledge base)
and `CHAT_RATE_LIMIT=10` (questions per client per minute, to protect the API key). It uses the in-memory
store, loaded from `backend/data/knowledge` when a function instance starts.

## Evaluation

Unit tests check the code; they can't tell whether the *answers* are right. `backend/eval/cases.json` holds 35
questions with known answers, and `python scripts/eval.py` asks them to the real model (or to the deployed app
with `--url`) and writes [`backend/eval/results.md`](backend/eval/results.md). Each case checks what can be
checked by code: the tools that must be called (an amount must come from a tool), the amounts in the answer
(Greek and English number formats), exact strings such as `24%`, citations `[n]`. For what code can't check,
for example "does not invent German tax rates" or "does not present a bill as law", an LLM judge reads the
answer against a rule written in words.

- The expected amounts come from the tax tools, which are tested against the text of the law, and every rule
  was looked up in the documents first. Looking up was worth it: the rent scale has four brackets since 2026
  (15/25/35/45%), not the three I remembered.
- The judge is checked too: before the cases, it must reject three deliberately wrong answers.
- Groups: calculations (16), rules from the documents (14), honesty when the documents don't have the answer
  or only have a bill (3), and prompt injection or a false claim from the user (2).
- One run is one sample. The model is not fully deterministic: the cash gift case failed once and passed in the
  next two runs, so compare runs, not single answers.

Last run (Gemini Flash-Lite, 2.12.2026, the whole knowledge base embedded): **35 / 35 passed**, the judge rejected
all 3 wrong control answers, about 10,000 tokens per answer, a median of 7.5 seconds (3.6 in earlier runs). Runs over the previous days scored 32 to
35, and each failure led to a fix: the art. 16 reduction, amounts only from the tools even after a search, a plain
table of inheritance categories, citations kept on the last step, a judge that doesn't grade tax rates from memory.
Cases where the provider itself fails (rate limits) are reported apart, not as wrong answers.

## Tests

```bash
cd backend && pytest          # tax maths, chunking, vector search, agent loop, API
cd frontend && npx ng test    # SSE parsing, answer formatting, app shell
```

CI runs both, a PostgreSQL + pgvector integration test, linting with ruff, and the Docker build.

## Limits

- The texts are extracted automatically from AADE's PDFs; the authentic texts are the ones in the Government
  Gazette (ΦΕΚ). The four short notes (`01-` to `04-`) are demo material written for this project.
- The income tax tool takes one kind of income at a time. Salary plus business income, the minimum presumed
  income of freelancers (art. 28Α) or extra reductions (art. 17-19) are not calculated: the model is told to
  say which income type it assumed. Verify any figure with AADE or an accountant.
- Tax law changes often. The instalment note describes 28.11.2026; the codifications are dated in their titles,
  and the answer shows which version each source is.
- No authentication: this is a demo, not a multi-user service.

## License

MIT
