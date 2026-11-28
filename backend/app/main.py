"""The FastAPI application: routes, startup, and how the parts are wired together.

Run it with:  uvicorn app.main:app --reload     (then open http://localhost:8000/docs)
"""

import json
import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.agent import Agent
from app.config import Settings, get_settings
from app.llm import LLM, create_llm
from app.rag.ingest import SUPPORTED, ingest, ingest_folder
from app.rag.store import MemoryStore, PgVectorStore, VectorStore
from app.schemas import ChatRequest, DocumentOut, HealthOut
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


def build_services(settings: Settings) -> Services:
    llm = create_llm(settings)
    store: VectorStore = PgVectorStore(settings.database_url) if settings.vector_store == "postgres" else MemoryStore()
    agent = Agent(llm, Toolbox(store, llm, settings.top_k), settings.max_agent_steps)
    return Services(settings, llm, store, agent)


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Runs once when the server starts (before the first request)
        app.state.services = services or build_services(settings)
        s = app.state.services
        folder = Path(settings.knowledge_dir)
        if s.store.count_chunks() == 0 and folder.is_dir():
            added = ingest_folder(folder, s.store, s.llm, settings.chunk_size, settings.chunk_overlap)
            log.info("loaded %d documents from %s", added, folder)
        yield  # the server runs while we are "inside" the yield

    app = FastAPI(title="TaxAssist GR", version="1.0.0", lifespan=lifespan)
    # The browser blocks calls from http://localhost:4200 to :8000 unless the server allows that origin
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

    def get_services(request: Request) -> Services:
        return request.app.state.services

    @app.get("/api/health", response_model=HealthOut)
    def health(s: Services = Depends(get_services)):
        return HealthOut(
            status="ok",
            llm_provider=s.settings.llm_provider,
            vector_store=s.settings.vector_store,
            chunks=s.store.count_chunks(),
        )

    @app.post("/api/chat")
    def chat(body: ChatRequest, s: Services = Depends(get_services)):
        history = [m.model_dump() for m in body.messages]

        def events() -> Iterator[str]:
            # Server-Sent Events: each event is a line "data: <json>" followed by an empty line
            try:
                for event in s.agent.run(history):
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            except Exception:
                log.exception("chat failed")
                yield f"data: {json.dumps({'type': 'error', 'message': 'Κάτι πήγε στραβά. Δοκίμασε ξανά.'})}\n\n"

        return StreamingResponse(
            events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )

    @app.get("/api/documents", response_model=list[DocumentOut])
    def list_documents(s: Services = Depends(get_services)):
        return [DocumentOut(**vars(d)) for d in s.store.list_documents()]

    @app.post("/api/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
    def upload_document(file: UploadFile, s: Services = Depends(get_services)):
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
    def delete_document(doc_id: int, s: Services = Depends(get_services)):
        if not s.store.delete_document(doc_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    return app


logging.basicConfig(level=logging.INFO)
app = create_app()
