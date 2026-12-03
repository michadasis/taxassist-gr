"""The FastAPI application: routes, startup, and how the parts are wired together.

Run it with:  uvicorn app.main:app --reload     (then open http://localhost:8000/docs)
"""

import json
import logging
import threading
from collections.abc import Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.agent import Agent
from app.config import Settings, get_settings
from app.llm import LLM, create_llm
from app.rag.catalog import read_catalog, read_header
from app.rag.index import load_index
from app.rag.ingest import SUPPORTED, add_unembedded, ingest, ingest_folder
from app.rag.store import MemoryStore, PgVectorStore, VectorStore
from app.ratelimit import RateLimiter
from app.schemas import ChatRequest, DocumentOut, FeedbackIn, HealthOut
from app.suggestions import Suggestions
from app.tools.registry import Toolbox

log = logging.getLogger("taxassist")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@dataclass
class Services:
    """Everything a request may need, created once at startup"""

    settings: Settings
    llm: LLM
    store: VectorStore
    agent: Agent
    suggestions: Suggestions


def build_services(settings: Settings) -> Services:
    llm = create_llm(settings)
    store: VectorStore = PgVectorStore(settings.database_url) if settings.vector_store == "postgres" else MemoryStore()
    catalog = read_catalog(Path(settings.knowledge_dir))
    agent = Agent(llm, Toolbox(store, llm, settings.top_k), settings.max_agent_steps, catalog)
    return Services(settings, llm, store, agent, Suggestions(store, llm))


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or get_settings()
    lock = threading.Lock()

    def ensure_services(app: FastAPI) -> Services:
        """Builds the services and loads the knowledge folder, once per process.

        Called at startup, and again by every request in case the platform skipped the startup event
        (serverless platforms like Vercel start the app on the first request). The lock stops two
        simultaneous first requests from loading the documents twice.
        """
        with lock:
            if getattr(app.state, "services", None) is None:
                s = services or build_services(settings)
                folder = Path(settings.knowledge_dir)
                if s.store.count_chunks() == 0:
                    # A prebuilt index is instant; embedding the folder costs time and API calls
                    loaded = load_index(
                        Path(settings.index_dir), s.store, settings.embedding_model, settings.embedding_dimensions
                    )
                    if loaded:
                        log.info("loaded %d documents from the prebuilt index", len(loaded))
                        if folder.is_dir():  # documents newer than the index: keyword search until embedded
                            extra = add_unembedded(
                                folder, s.store, set(loaded), settings.chunk_size, settings.chunk_overlap
                            )
                            log.info("added %d documents without embeddings", extra)
                    elif folder.is_dir():
                        added = ingest_folder(folder, s.store, s.llm, settings.chunk_size, settings.chunk_overlap)
                        log.info("embedded %d documents from %s", added, folder)
                app.state.services = s
            return app.state.services

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ensure_services(app)  # runs once when the server starts, before the first request
        yield  # the server runs while we are "inside" the yield

    app = FastAPI(title="TaxAssist GR", version="1.0.0", lifespan=lifespan)
    # The browser blocks calls from http://localhost:4200 to :8000 unless the server allows that origin
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

    def get_services(request: Request) -> Services:
        return ensure_services(request.app)

    limiter = RateLimiter(settings.chat_rate_limit)
    feedback_limiter = RateLimiter(settings.chat_rate_limit * 3)  # 0 = no limit, as for the chat
    feedback_lock = threading.Lock()

    def client_ip(request: Request) -> str:
        # Behind a proxy (Vercel, nginx) the real address is the first one in X-Forwarded-For
        forwarded = request.headers.get("x-forwarded-for", "")
        return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")

    def writable(s: Services = Depends(get_services)) -> Services:
        if s.settings.read_only:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Read-only demo: run the app locally to change documents")
        return s

    @app.get("/api/health", response_model=HealthOut)
    def health(s: Services = Depends(get_services)):
        return HealthOut(
            status="ok",
            llm_provider=s.settings.llm_provider,
            vector_store=s.settings.vector_store,
            chunks=s.store.count_chunks(),
            read_only=s.settings.read_only,
        )

    @app.get("/api/suggestions")
    def suggestions(s: Services = Depends(get_services)):
        """Example questions for the home screen, different on every call"""
        return {"questions": s.suggestions.get(4)}

    @app.post("/api/chat")
    def chat(body: ChatRequest, request: Request, s: Services = Depends(get_services)):
        if not limiter.allow(client_ip(request)):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many questions, try again in a minute")
        history = [m.model_dump() for m in body.messages]

        def events() -> Iterator[str]:
            # Server-Sent Events: each event is a line "data: <json>" followed by an empty line
            try:
                for event in s.agent.run(history):
                    if event["type"] == "done":
                        st = event["stats"]  # one line per answer: enough to see cost and speed in the logs
                        log.info(
                            "answered in %.1fs, %d model calls, %d+%d tokens, tools %s",
                            st["seconds"],
                            st["model_calls"],
                            st["prompt_tokens"],
                            st["completion_tokens"],
                            st["tools"],
                        )
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            except Exception:
                log.exception("chat failed")
                yield f"data: {json.dumps({'type': 'error', 'message': 'Κάτι πήγε στραβά. Δοκίμασε ξανά.'})}\n\n"

        return StreamingResponse(
            events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )

    @app.post("/api/feedback", status_code=status.HTTP_204_NO_CONTENT)
    def feedback(body: FeedbackIn, request: Request, s: Services = Depends(get_services)):
        if not feedback_limiter.allow(client_ip(request)):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")
        record = {"at": datetime.now(UTC).isoformat(timespec="seconds"), **body.model_dump()}
        line = json.dumps(record, ensure_ascii=False)
        log.info("feedback %s", line)  # on Vercel the disk is read-only, so the log is where it is kept
        if not s.settings.read_only and s.settings.feedback_file:
            with feedback_lock, open(s.settings.feedback_file, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    @app.get("/api/documents", response_model=list[DocumentOut])
    def list_documents(s: Services = Depends(get_services)):
        catalog = s.agent.catalog  # title and official link, read from each document's header
        documents = s.store.list_documents()
        for d in documents:
            if d.name not in catalog:
                # An uploaded document: its header ("# Title") is in its first chunk, which lives in the store
                # (in PostgreSQL it outlives a restart, the catalog does not)
                catalog[d.name] = read_header(s.store.first_chunk(d.id))
        return [DocumentOut(**vars(d), **catalog[d.name]) for d in documents]

    @app.post("/api/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
    def upload_document(file: UploadFile, s: Services = Depends(writable)):
        name = file.filename or "document"
        if Path(name).suffix.lower() not in SUPPORTED:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Supported files: {', '.join(sorted(SUPPORTED))}")
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The file is larger than 10 MB")
        try:
            doc = ingest(name, data, s.store, s.llm, s.settings.chunk_size, s.settings.chunk_overlap)
        except ValueError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
        return DocumentOut(**vars(doc))

    @app.delete("/api/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_document(doc_id: int, s: Services = Depends(writable)):
        if not s.store.delete_document(doc_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    return app


logging.basicConfig(level=logging.INFO)
app = create_app()
