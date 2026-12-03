"""Where the chunks and their embeddings live, and how we find the closest ones to a question.

Two implementations with the same methods (the VectorStore Protocol):
- MemoryStore: a Python list. Starts instantly, forgets everything on restart. For development and tests.
- PgVectorStore: PostgreSQL with the pgvector extension. Persistent, and the search runs inside the database.
The rest of the app only knows the Protocol, so switching is one setting (VECTOR_STORE).
Both also do keyword search, for hybrid search (see keyword.py).
"""

import math
import random
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

from app.rag.keyword import BM25, STOPWORDS, tokenize


@dataclass
class DocumentInfo:
    id: int
    name: str
    chunks: int
    created_at: datetime


@dataclass
class SearchResult:
    document: str
    position: int  # which chunk of the document (0 = first)
    content: str
    score: float  # cosine similarity (1 = same direction, 0 = unrelated) or keyword score


class VectorStore(Protocol):
    def add_document(self, name: str, chunks: list[str], embeddings: list[list[float]]) -> DocumentInfo: ...
    def search(self, embedding: list[float], k: int) -> list[SearchResult]: ...
    def keyword_search(self, query: str, k: int) -> list[SearchResult]: ...
    def list_documents(self) -> list[DocumentInfo]: ...
    def delete_document(self, doc_id: int) -> bool: ...
    def count_chunks(self) -> int: ...
    def sample_passages(self, n: int) -> list[str]: ...
    def first_chunk(self, doc_id: int) -> str: ...


def is_passage(text: str) -> bool:
    """Real content, not a short piece or a table of contents (many "Άρθρο" headings in one chunk)"""
    return len(text) > 600 and text.count("Άρθρο ") < 6


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """cos(angle) between two vectors: dot product divided by the product of their lengths"""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


@dataclass
class _StoredChunk:
    doc_id: int
    position: int
    content: str
    embedding: list[float] | None  # None: not embedded yet, found only by keyword search


@dataclass
class MemoryStore:
    _docs: dict[int, DocumentInfo] = field(default_factory=dict)
    _chunks: list[_StoredChunk] = field(default_factory=list)
    _next_id: int = 1
    _bm25: BM25 | None = None  # built on the first keyword search, dropped when the chunks change

    def add_document(self, name: str, chunks: list[str], embeddings: list[list[float] | None]) -> DocumentInfo:
        doc = DocumentInfo(id=self._next_id, name=name, chunks=len(chunks), created_at=datetime.now(UTC))
        self._next_id += 1
        self._docs[doc.id] = doc
        for i, (text, emb) in enumerate(zip(chunks, embeddings, strict=True)):
            self._chunks.append(_StoredChunk(doc.id, i, text, emb))
        self._bm25 = None
        return doc

    def search(self, embedding: list[float], k: int) -> list[SearchResult]:
        # Exact search: compare the question with every chunk. Fine for thousands of chunks.
        scored = [(cosine_similarity(embedding, c.embedding), c) for c in self._chunks if c.embedding]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [SearchResult(self._docs[c.doc_id].name, c.position, c.content, round(s, 4)) for s, c in scored[:k]]

    def keyword_search(self, query: str, k: int) -> list[SearchResult]:
        if self._bm25 is None:
            self._bm25 = BM25([c.content for c in self._chunks])
        hits = self._bm25.search(query, k)
        return [self._result(self._chunks[i], s) for i, s in hits]

    def _result(self, c: _StoredChunk, score: float) -> SearchResult:
        return SearchResult(self._docs[c.doc_id].name, c.position, c.content, round(score, 4))

    def list_documents(self) -> list[DocumentInfo]:
        return sorted(self._docs.values(), key=lambda d: d.id)

    def delete_document(self, doc_id: int) -> bool:
        if doc_id not in self._docs:
            return False
        del self._docs[doc_id]
        self._chunks = [c for c in self._chunks if c.doc_id != doc_id]
        self._bm25 = None
        return True

    def sample_passages(self, n: int) -> list[str]:
        """Random passages, from as many different documents as possible"""
        by_document: dict[int, list[str]] = {}
        for c in self._chunks:
            if is_passage(c.content):
                by_document.setdefault(c.doc_id, []).append(c.content)
        documents = list(by_document.values())
        random.shuffle(documents)
        passages = [random.choice(chunks) for chunks in documents[:n]]
        while len(passages) < n and documents:
            passages.append(random.choice(random.choice(documents)))
        return passages

    def first_chunk(self, doc_id: int) -> str:
        return next((c.content for c in self._chunks if c.doc_id == doc_id and c.position == 0), "")

    def count_chunks(self) -> int:
        return len(self._chunks)


SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS documents (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS chunks (
    id          SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    content     TEXT NOT NULL,
    embedding   vector  -- NULL: not embedded yet, found by keyword search only
);
ALTER TABLE chunks ALTER COLUMN embedding DROP NOT NULL;  -- databases made before that
CREATE INDEX IF NOT EXISTS chunks_document_idx ON chunks(document_id);
CREATE INDEX IF NOT EXISTS chunks_text_idx ON chunks USING gin (to_tsvector('greek', content));
"""


class PgVectorStore:
    """PostgreSQL + pgvector. `<=>` is pgvector's cosine distance operator (distance = 1 - similarity)."""

    def __init__(self, database_url: str):
        import psycopg  # imported here so the memory mode does not need a database driver
        from pgvector.psycopg import register_vector

        self._psycopg = psycopg
        self._register = register_vector
        self._url = database_url
        with psycopg.connect(self._url, autocommit=True) as conn:
            conn.execute(SCHEMA)

    def _connect(self):
        # One short connection per call keeps the code simple. A real service would use a pool.
        conn = self._psycopg.connect(self._url)
        self._register(conn)
        return conn

    def add_document(self, name: str, chunks: list[str], embeddings: list[list[float]]) -> DocumentInfo:
        import numpy as np

        with self._connect() as conn:  # one transaction: either the whole document is saved or nothing
            row = conn.execute("INSERT INTO documents (name) VALUES (%s) RETURNING id, created_at", (name,)).fetchone()
            doc_id, created = row
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO chunks (document_id, position, content, embedding) VALUES (%s, %s, %s, %s)",
                    [
                        (doc_id, i, text, None if emb is None else np.array(emb))
                        for i, (text, emb) in enumerate(zip(chunks, embeddings, strict=True))
                    ],
                )
        return DocumentInfo(id=doc_id, name=name, chunks=len(chunks), created_at=created)

    def search(self, embedding: list[float], k: int) -> list[SearchResult]:
        import numpy as np

        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT d.name, c.position, c.content, 1 - (c.embedding <=> %(q)s) AS score
                FROM chunks c JOIN documents d ON d.id = c.document_id
                WHERE c.embedding IS NOT NULL
                ORDER BY c.embedding <=> %(q)s
                LIMIT %(k)s
                """,
                {"q": np.array(embedding), "k": k},
            ).fetchall()
        return [SearchResult(name, pos, content, round(float(score), 4)) for name, pos, content, score in rows]

    def keyword_search(self, query: str, k: int) -> list[SearchResult]:
        """PostgreSQL's own full-text search, with its Greek stemmer: any of the query's words may match"""
        words = [w for w in re.findall(r"\w+", query.lower()) if w not in STOPWORDS and tokenize(w)]
        if not words:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT d.name, c.position, c.content, ts_rank(to_tsvector('greek', c.content), q) AS score
                FROM chunks c JOIN documents d ON d.id = c.document_id, to_tsquery('greek', %(q)s) q
                WHERE to_tsvector('greek', c.content) @@ q
                ORDER BY score DESC
                LIMIT %(k)s
                """,
                {"q": " | ".join(words), "k": k},
            ).fetchall()
        return [SearchResult(name, pos, content, round(float(score), 4)) for name, pos, content, score in rows]

    def list_documents(self) -> list[DocumentInfo]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT d.id, d.name, COUNT(c.id), d.created_at
                FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
                GROUP BY d.id ORDER BY d.id
                """
            ).fetchall()
        return [DocumentInfo(id=r[0], name=r[1], chunks=r[2], created_at=r[3]) for r in rows]

    def delete_document(self, doc_id: int) -> bool:
        with self._connect() as conn:
            deleted = conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,)).rowcount
        return deleted > 0  # the chunks go too, thanks to ON DELETE CASCADE

    def sample_passages(self, n: int) -> list[str]:
        """One random passage per document (DISTINCT ON keeps the first row of each document after the
        random order), then n of those documents at random"""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT ON (document_id) content FROM chunks
                WHERE length(content) > 600
                ORDER BY document_id, random()
                """
            ).fetchall()
        passages = [content for (content,) in rows if is_passage(content)]
        random.shuffle(passages)
        return passages[:n]

    def first_chunk(self, doc_id: int) -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content FROM chunks WHERE document_id = %s AND position = 0", (doc_id,)
            ).fetchone()
        return row[0] if row else ""

    def count_chunks(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
