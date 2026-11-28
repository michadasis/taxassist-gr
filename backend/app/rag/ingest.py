"""Ingestion: file -> text -> chunks -> embeddings -> vector store.

This is the "indexing" half of RAG and runs when a document is uploaded, not when a question is asked.
"""

import io
from pathlib import Path

from app.llm import LLM
from app.rag.chunking import split_text
from app.rag.store import DocumentInfo, VectorStore

SUPPORTED = {".txt", ".md", ".pdf"}


def extract_text(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix in (".txt", ".md"):
        return data.decode("utf-8", errors="replace")
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        # Scanned PDFs have no text layer and give empty pages; those would need OCR
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    raise ValueError(f"unsupported file type '{suffix}', use one of {sorted(SUPPORTED)}")


def ingest(name: str, data: bytes, store: VectorStore, llm: LLM, chunk_size: int, overlap: int) -> DocumentInfo:
    text = extract_text(name, data)
    chunks = split_text(text, chunk_size, overlap)
    if not chunks:
        raise ValueError("the document has no text")
    # Each chunk is embedded with its document name in front: it helps the search find the right document
    embeddings = llm.embed([f"{name}\n{chunk}" for chunk in chunks])
    return store.add_document(name, chunks, embeddings)


def ingest_folder(folder: Path, store: VectorStore, llm: LLM, chunk_size: int, overlap: int) -> int:
    """Loads every supported file of a folder. Returns how many documents were added."""
    count = 0
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() in SUPPORTED:
            ingest(path.name, path.read_bytes(), store, llm, chunk_size, overlap)
            count += 1
    return count
