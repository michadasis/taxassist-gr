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
    assert load_index(tmp_path / "index", store, "fake-model", None) == 2
    assert {d.name for d in store.list_documents()} == {"fpa.md", "e1.txt"}
    [query] = llm.embed(["συντελεστής ΦΠΑ"])
    assert store.search(query, k=1)[0].document == "fpa.md"


def test_an_index_from_another_model_is_not_used(tmp_path):
    build_index(make_folder(tmp_path), tmp_path / "index", FakeLLM(), "fake-model", None, 800, 150)
    store = MemoryStore()
    assert load_index(tmp_path / "index", store, "other-model", None) == 0
    assert load_index(tmp_path / "index", store, "fake-model", 768) == 0
    assert store.count_chunks() == 0


def test_no_index_folder(tmp_path):
    assert load_index(tmp_path / "missing", MemoryStore(), "fake-model", None) == 0
