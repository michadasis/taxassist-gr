"""A prebuilt index: the knowledge folder already chunked and embedded, saved to two files.

Embedding thousands of chunks takes minutes and API quota. Doing it every time a server starts
(and on serverless platforms that happens often) would be slow and wasteful, so scripts/build_index.py
does it once and the server only reads the result:

    data/index/index.json       which documents, their chunks, and the model that embedded them
    data/index/embeddings.f32   all vectors, float32, one after the other (rows x dimensions)

Vectors are normalized to length 1 when saved, so cosine similarity is just a dot product.
The index is only used if it was built with the same embedding model and size as the app uses now:
vectors from different models live in different "spaces" and can't be compared.
"""

import json
import logging
import math
from array import array
from pathlib import Path

from app.llm import LLM
from app.rag.chunking import split_text
from app.rag.ingest import SUPPORTED, embedding_inputs, extract_text
from app.rag.store import VectorStore

log = logging.getLogger("taxassist")
META = "index.json"
VECTORS = "embeddings.f32"


def normalize(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def build_index(
    folder: Path, out: Path, llm: LLM, model: str, dimensions: int | None, chunk_size: int, overlap: int
) -> int:
    """Chunks and embeds every supported file in folder, writes the index to out. Returns the chunk count.

    A document whose embedding fails (e.g. the API's daily limit) is left out of the index; the server
    still finds it by keyword search, and the next run (with a cache, see scripts/build_index.py) adds it.
    """
    documents = []
    vectors = array("f")
    dims = None
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() not in SUPPORTED:
            continue
        text = extract_text(path.name, path.read_bytes())
        chunks = split_text(text, chunk_size, overlap)
        if not chunks:
            continue
        log.info("embedding %s (%d chunks)", path.name, len(chunks))
        try:
            embeddings = llm.embed(embedding_inputs(path.name, text, chunks))
        except Exception as e:
            log.warning("skipping %s for now: %s", path.name, e)
            continue
        for emb in embeddings:
            dims = dims or len(emb)
            vectors.extend(normalize(emb))
        documents.append({"name": path.name, "chunks": chunks})

    out.mkdir(parents=True, exist_ok=True)
    meta = {
        "embedding_model": model,
        "dimensions": dims,
        "requested_dimensions": dimensions,
        "chunk_size": chunk_size,
        "chunk_overlap": overlap,
        "documents": documents,
    }
    (out / META).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    with open(out / VECTORS, "wb") as f:
        vectors.tofile(f)
    return sum(len(d["chunks"]) for d in documents)


def load_index(out: Path, store: VectorStore, model: str, dimensions: int | None) -> list[str]:
    """Loads a prebuilt index into the store. Returns the loaded document names ([] if no usable index)."""
    meta_path, vec_path = out / META, out / VECTORS
    if not meta_path.exists() or not vec_path.exists():
        return []
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if meta["embedding_model"] != model or meta["requested_dimensions"] != dimensions:
        log.info(
            "prebuilt index is for %s/%s, the app uses %s/%s: not loading it",
            meta["embedding_model"],
            meta["requested_dimensions"],
            model,
            dimensions,
        )
        return []
    vectors = array("f")
    vectors.frombytes(vec_path.read_bytes())
    dims = meta["dimensions"]
    row = 0
    for doc in meta["documents"]:
        n = len(doc["chunks"])
        embeddings = [vectors[(row + i) * dims : (row + i + 1) * dims].tolist() for i in range(n)]
        store.add_document(doc["name"], doc["chunks"], embeddings)
        row += n
    return [doc["name"] for doc in meta["documents"]]
