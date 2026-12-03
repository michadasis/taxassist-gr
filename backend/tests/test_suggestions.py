import json
import random
import re

from app.llm import TextDelta
from app.llm_fake import FakeLLM
from app.rag.store import MemoryStore
from app.suggestions import Suggestions, calculation_question

PASSAGE = "Ο φόρος προστιθέμενης αξίας υπολογίζεται με κανονικό συντελεστή 24%. " * 12


class QuestionWriter(FakeLLM):
    """Answers the suggestions prompt with a JSON array, like a real model"""

    def stream_chat(self, messages, tools):
        n = messages[-1]["content"].count("\n[") + 1
        yield TextDelta(json.dumps([f"Ερώτηση νούμερο {i} για τον ΦΠΑ;" for i in range(n)], ensure_ascii=False))


def store_with(documents: int) -> MemoryStore:
    store = MemoryStore()
    for d in range(documents):
        store.add_document(f"doc{d}.md", [PASSAGE], [None])
    return store


def test_three_questions_from_the_documents_and_one_calculation():
    questions = Suggestions(store_with(5), QuestionWriter(), random.Random(1)).get(4)
    assert len(questions) == 4 and len(set(questions)) == 4
    assert sum("Ερώτηση νούμερο" in q for q in questions) == 3


def test_without_a_working_model_all_questions_are_calculations():
    questions = Suggestions(store_with(5), FakeLLM(), random.Random(2)).get(4)  # FakeLLM writes no JSON
    assert len(questions) == 4 and len(set(questions)) == 4
    assert all("€" in q for q in questions)


def test_calculation_questions_use_greek_number_format():
    rng = random.Random(3)
    for _ in range(20):
        _, q = calculation_question(rng)
        assert "€" in q and not re.search(r"\d,\d", q)  # 25.000, not 25,000


def test_the_pool_is_reused_so_page_views_cost_nothing():
    llm = QuestionWriter()
    calls = []
    original = llm.stream_chat
    llm.stream_chat = lambda m, t: (calls.append(1), (yield from original(m, t)))[1]
    s = Suggestions(store_with(5), llm, random.Random(4))
    s.get(4)
    s.get(4)
    assert len(calls) == 1


def test_calculation_questions_on_one_screen_are_of_different_kinds():
    # FakeLLM writes no JSON: all four questions are calculations
    for seed in range(20):
        questions = Suggestions(store_with(5), FakeLLM(), random.Random(seed)).get(4)
        income = [q for q in questions if "φόρο εισοδήματος" in q or "Πόσο φόρο πληρώνω" in q]
        assert len(income) <= 1, questions
        assert len(set(questions)) == len(questions)
