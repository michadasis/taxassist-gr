from app.llm_fake import FakeLLM
from app.rag.index import build_index, load_index
from app.rag.store import MemoryStore


def make_folder(tmp_path):
    folder = tmp_path / "knowledge"
    folder.mkdir()
    (folder / "fpa.md").write_text("# Κώδικας ΦΠΑ\n\nΟ κανονικός συντελεστής ΦΠΑ είναι 24%.", encoding="utf-8")
    (folder / "e1.txt").write_text("Η δήλωση Ε1 υποβάλλεται στο myAADE μέχρι τον Ιούλιο.", encoding="utf-8")
    (folder / "image.png").write_bytes(b"not a document")
    return folder


def test_a_built_index_loads_back_and_searches(tmp_path):
    llm = FakeLLM()
    count = build_index(make_folder(tmp_path), tmp_path / "index", llm, "fake-model", None, 800, 150)
    assert count == 2

    store = MemoryStore()
    assert sorted(load_index(tmp_path / "index", store, "fake-model", None)) == ["e1.txt", "fpa.md"]
    assert {d.name for d in store.list_documents()} == {"fpa.md", "e1.txt"}
    [query] = llm.embed(["συντελεστής ΦΠΑ"])
    assert store.search(query, k=1)[0].document == "fpa.md"


def test_an_index_from_another_model_is_not_used(tmp_path):
    build_index(make_folder(tmp_path), tmp_path / "index", FakeLLM(), "fake-model", None, 800, 150)
    store = MemoryStore()
    assert load_index(tmp_path / "index", store, "other-model", None) == []
    assert load_index(tmp_path / "index", store, "fake-model", 768) == []
    assert store.count_chunks() == 0


def test_no_index_folder(tmp_path):
    assert load_index(tmp_path / "missing", MemoryStore(), "fake-model", None) == []


class FailsOnSecondDocument:
    """Embeds the first document, then fails like an API whose daily limit ran out."""

    def __init__(self):
        from app.llm_fake import FakeLLM

        self.fake, self.calls = FakeLLM(), 0

    def embed(self, texts):
        self.calls += 1
        if self.calls > 1:
            raise RuntimeError("429 daily quota")
        return self.fake.embed(texts)


def test_a_document_that_fails_to_embed_is_left_for_later(tmp_path):
    count = build_index(make_folder(tmp_path), tmp_path / "index", FailsOnSecondDocument(), "m", None, 800, 150)
    assert count == 1
    assert load_index(tmp_path / "index", MemoryStore(), "m", None) == ["e1.txt"]


def test_unembedded_documents_are_found_by_keywords(tmp_path):
    from app.rag.ingest import add_unembedded

    store = MemoryStore()
    assert add_unembedded(make_folder(tmp_path), store, {"e1.txt"}, 800, 150) == 1
    hits = store.keyword_search("συντελεστής ΦΠΑ", k=3)
    assert hits and hits[0].document == "fpa.md"
    assert store.search(FakeLLM().embed(["ΦΠΑ"])[0], k=3) == []  # no embeddings: not in vector search
