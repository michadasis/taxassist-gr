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


def embedding_inputs(name: str, text: str, chunks: list[str]) -> list[str]:
    """What gets embedded for each chunk: the document's title in front of the chunk text.

    A chunk from the middle of a law ("...the rate is reduced to 13%...") doesn't say which law it is from.
    With the title in front, a question about VAT finds chunks of the VAT code more easily.
    The title is the first line if it is a Markdown heading ("# Κώδικας ΦΠΑ"), otherwise the file name.
    """
    first = text.lstrip().split("\n", 1)[0]
    title = first[2:].strip() if first.startswith("# ") else name
    return [f"{title}\n{chunk}" for chunk in chunks]


def ingest(name: str, data: bytes, store: VectorStore, llm: LLM, chunk_size: int, overlap: int) -> DocumentInfo:
    text = extract_text(name, data)
    chunks = split_text(text, chunk_size, overlap)
    if not chunks:
        raise ValueError("the document has no text")
    embeddings = llm.embed(embedding_inputs(name, text, chunks))
    return store.add_document(name, chunks, embeddings)


def ingest_folder(folder: Path, store: VectorStore, llm: LLM, chunk_size: int, overlap: int) -> int:
    """Loads every supported file of a folder. Returns how many documents were added."""
    count = 0
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() in SUPPORTED:
            ingest(path.name, path.read_bytes(), store, llm, chunk_size, overlap)
            count += 1
    return count


def add_unembedded(folder: Path, store: VectorStore, skip: set[str], chunk_size: int, overlap: int) -> int:
    """Adds the folder's documents that are not in skip WITHOUT embeddings: found by keyword search only.

    For documents added to the folder after the prebuilt index was built. No API call is made, so the
    server starts fast and they are searchable at once; scripts/build_index.py embeds them later.
    """
    count = 0
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() in SUPPORTED and path.name not in skip:
            chunks = split_text(extract_text(path.name, path.read_bytes()), chunk_size, overlap)
            if chunks:
                store.add_document(path.name, chunks, [None] * len(chunks))
                count += 1
    return count
