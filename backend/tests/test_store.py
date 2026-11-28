from app.llm_fake import FakeLLM
from app.rag.store import MemoryStore, cosine_similarity


def test_cosine_similarity_basics():
    assert cosine_similarity([1, 0], [1, 0]) == 1
    assert cosine_similarity([1, 0], [0, 1]) == 0
    assert cosine_similarity([1, 0], [-1, 0]) == -1
    assert cosine_similarity([0, 0], [1, 0]) == 0  # no division by zero


def test_search_returns_the_closest_chunk_first():
    llm = FakeLLM()
    store = MemoryStore()
    chunks = [
        "Ο ΦΠΑ στην Ελλάδα είναι 24%",
        "Η φορολογική δήλωση υποβάλλεται στο myAADE",
        "Ο καιρός σήμερα είναι ωραίος",
    ]
    store.add_document("doc.md", chunks, llm.embed(chunks))
    [query] = llm.embed(["Πόσος είναι ο ΦΠΑ;"])
    results = store.search(query, k=2)
    assert results[0].content == chunks[0]
    assert len(results) == 2


def test_delete_removes_the_chunks_too():
    llm = FakeLLM()
    store = MemoryStore()
    doc = store.add_document("a.md", ["ένα", "δύο"], llm.embed(["ένα", "δύο"]))
    assert store.count_chunks() == 2
    assert store.delete_document(doc.id) is True
    assert store.count_chunks() == 0
    assert store.delete_document(doc.id) is False
