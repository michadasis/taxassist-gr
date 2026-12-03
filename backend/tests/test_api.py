import json

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def isolated_settings(tmp_path, **overrides) -> Settings:
    """Settings that ignore the developer's .env and any prebuilt index: tests must not depend on the machine."""
    return Settings(
        _env_file=None,
        llm_provider="fake",
        vector_store="memory",
        knowledge_dir=str(tmp_path),
        index_dir=str(tmp_path / "no-index"),
        **overrides,
    )


@pytest.fixture
def client(tmp_path):
    (tmp_path / "fpa.md").write_text("# ΦΠΑ\n\nΟ κανονικός συντελεστής ΦΠΑ είναι 24%.", encoding="utf-8")
    settings = isolated_settings(tmp_path)
    with TestClient(create_app(settings)) as c:  # "with" runs the startup (lifespan)
        yield c


def sse_events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_health_reports_the_loaded_knowledge(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["chunks"] == 1


def test_chat_streams_tool_call_tokens_and_done(client):
    question = "Πόσος φόρος για 25.000 € το 2026;"
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": question}]})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r)
    assert events[0]["type"] == "tool_call" and events[0]["name"] == "calculate_income_tax"
    answer = "".join(e["text"] for e in events if e["type"] == "token")
    assert "3,683.00" in answer  # a salary by default: scale 4,200 minus the art. 16 reduction
    assert events[-1]["type"] == "done"


def test_chat_rejects_an_empty_conversation(client):
    assert client.post("/api/chat", json={"messages": []}).status_code == 422


def test_upload_list_and_delete_a_document(client):
    file = ("notes.txt", "Η προθεσμία είναι τον Ιούλιο.".encode(), "text/plain")
    r = client.post("/api/documents", files={"file": file})
    assert r.status_code == 201
    doc = r.json()
    assert doc["name"] == "notes.txt" and doc["chunks"] == 1
    assert len(client.get("/api/documents").json()) == 2
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 404


def test_upload_rejects_unsupported_files(client):
    r = client.post("/api/documents", files={"file": ("virus.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400


@pytest.fixture
def demo_client(tmp_path):
    (tmp_path / "fpa.md").write_text("Ο ΦΠΑ είναι 24%.", encoding="utf-8")
    settings = isolated_settings(tmp_path, read_only=True, chat_rate_limit=2)
    with TestClient(create_app(settings)) as c:
        yield c


def test_read_only_demo_refuses_changes(demo_client):
    assert demo_client.get("/api/health").json()["read_only"] is True
    r = demo_client.post("/api/documents", files={"file": ("a.txt", b"x", "text/plain")})
    assert r.status_code == 403
    assert demo_client.delete("/api/documents/1").status_code == 403
    assert len(demo_client.get("/api/documents").json()) == 1


def test_chat_rate_limit(demo_client):
    body = {"messages": [{"role": "user", "content": "ΦΠΑ;"}]}
    assert [demo_client.post("/api/chat", json=body).status_code for _ in range(3)] == [200, 200, 429]


def test_suggestions_endpoint(client):
    questions = client.get("/api/suggestions").json()["questions"]
    assert len(questions) == 4 and all(isinstance(q, str) and q for q in questions)


def test_feedback_is_saved_as_one_json_line(tmp_path):
    settings = isolated_settings(tmp_path, feedback_file=str(tmp_path / "feedback.jsonl"))
    with TestClient(create_app(settings)) as c:
        r = c.post("/api/feedback", json={"rating": "down", "question": "Πόσος ΦΠΑ;", "answer": "λάθος"})
        assert r.status_code == 204
        assert c.post("/api/feedback", json={"rating": "meh", "question": "x", "answer": "y"}).status_code == 422
    [line] = (tmp_path / "feedback.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["rating"] == "down"


def test_read_only_feedback_is_not_written_to_disk(tmp_path):
    settings = isolated_settings(tmp_path, read_only=True, feedback_file=str(tmp_path / "feedback.jsonl"))
    with TestClient(create_app(settings)) as c:
        assert c.post("/api/feedback", json={"rating": "up", "question": "x", "answer": "y"}).status_code == 204
    assert not (tmp_path / "feedback.jsonl").exists()


def test_documents_carry_their_title_and_official_link(tmp_path):
    (tmp_path / "kfe.txt").write_text(
        "# Κώδικας Φορολογίας Εισοδήματος\n\nΠηγή: https://minfin.gov.gr/kfe.pdf\n\nΆρθρο 1", encoding="utf-8"
    )
    with TestClient(create_app(isolated_settings(tmp_path))) as c:
        [doc] = c.get("/api/documents").json()
    assert doc["title"] == "Κώδικας Φορολογίας Εισοδήματος" and doc["url"] == "https://minfin.gov.gr/kfe.pdf"


def test_an_uploaded_document_gets_the_title_of_its_header(tmp_path):
    with TestClient(create_app(isolated_settings(tmp_path))) as c:
        text = "# Εγκύκλιος για τις δόσεις\n\nΚείμενο της εγκυκλίου.".encode()
        doc = c.post("/api/documents", files={"file": ("egkyklios.md", text, "text/markdown")}).json()
        [listed] = [d for d in c.get("/api/documents").json() if d["id"] == doc["id"]]
    assert listed["title"] == "Εγκύκλιος για τις δόσεις"
