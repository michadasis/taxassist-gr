"""Integration test against a real PostgreSQL with pgvector. Runs in CI (see ci.yml); skipped locally
unless TEST_DATABASE_URL points at a database, e.g. the one from docker compose."""

import os

import pytest

from app.llm_fake import FakeLLM

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


def test_add_search_and_delete_in_postgres():
    from app.rag.store import PgVectorStore

    llm = FakeLLM()
    store = PgVectorStore(URL)
    chunks = ["Ο κανονικός συντελεστής ΦΠΑ είναι 24%", "Η δήλωση Ε1 υποβάλλεται στο myAADE"]
    doc = store.add_document("test.md", chunks, llm.embed(chunks))
    try:
        [query] = llm.embed(["συντελεστής ΦΠΑ"])
        best = store.search(query, k=1)[0]
        assert best.content == chunks[0]
        assert 0 < best.score <= 1
        assert any(d.id == doc.id and d.chunks == 2 for d in store.list_documents())
        # Full-text search with the Greek stemmer: another form of the word still matches
        hits = store.keyword_search("συντελεστές", k=5)
        assert any(h.content == chunks[0] for h in hits)
        assert store.keyword_search("και του", k=5) == []  # only stopwords: no query
    finally:
        assert store.delete_document(doc.id)


def test_chunks_without_embeddings_are_found_by_keywords_only():
    from app.rag.store import PgVectorStore

    llm = FakeLLM()
    store = PgVectorStore(URL)
    doc = store.add_document("new.md", ["Ο φόρος πολυτελείας καταργήθηκε"], [None])  # not in the index yet
    try:
        [query] = llm.embed(["φόρος πολυτελείας"])
        assert all(r.document != "new.md" for r in store.search(query, k=50))
        assert any(r.document == "new.md" for r in store.keyword_search("πολυτελείας", k=5))
    finally:
        assert store.delete_document(doc.id)


def test_random_passages_come_from_postgres_too():
    from app.rag.store import PgVectorStore

    llm = FakeLLM()
    store = PgVectorStore(URL)
    long_text = "Ο φόρος υπολογίζεται κλιμακωτά για κάθε τμήμα του εισοδήματος. " * 15
    doc = store.add_document("passages.md", [long_text, "μικρό"], llm.embed([long_text, "μικρό"]))
    try:
        assert long_text in store.sample_passages(50)  # the short chunk is never picked
    finally:
        assert store.delete_document(doc.id)


def test_first_chunk_from_postgres():
    from app.rag.store import PgVectorStore

    store = PgVectorStore(URL)
    doc = store.add_document("head.md", ["# Τίτλος\n\nπρώτο", "δεύτερο"], [None, None])
    try:
        assert store.first_chunk(doc.id).startswith("# Τίτλος")
    finally:
        assert store.delete_document(doc.id)
