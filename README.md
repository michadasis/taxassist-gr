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
- **Tools for every amount:** income tax with the 2026 scale and its lower rates for children and young people
  (art. 15 of the Income Tax Code), the scale itself, inheritance / gift / parental benefit tax with the official
  scales (art. 78, 79, 98 of the Property Tax Code, the category worked out from the relationship), and VAT.
- **Fresh example questions on every visit:** the server picks random passages from the knowledge base and the
  model writes a question each passage answers, plus one calculation with random numbers.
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
1,000 embedding requests per day per model, which a smaller chunk size (2,400 chunks) did not fit.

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

## Tests

```bash
cd backend && pytest          # tax maths, chunking, vector search, agent loop, API
cd frontend && npx ng test    # SSE parsing, answer formatting, app shell
```

CI runs both, a PostgreSQL + pgvector integration test, linting with ruff, and the Docker build.

## Limits

- The texts are extracted automatically from AADE's PDFs; the authentic texts are the ones in the Government
  Gazette (ΦΕΚ). The four short notes (`01-` to `04-`) are demo material written for this project.
- The Income Tax Code is not in the knowledge base yet (no official consolidated PDF was found); income tax
  is covered by the calculation tool.
- The income tax tool applies only the scale: no employee tax reduction, no special rates for young people or
  families. Verify any figure with AADE or an accountant.
- No authentication: this is a demo, not a multi-user service.

## License

MIT
