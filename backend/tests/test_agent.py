"""The agent loop with a scripted model: we decide exactly what the "model" says at every step."""

import json

from app.agent import Agent, source_dict
from app.llm import TextDelta, ToolCall, ToolCalls
from app.llm_fake import FakeLLM
from app.rag.store import MemoryStore
from app.tools.registry import Toolbox


class ScriptedLLM(FakeLLM):
    """Plays back a list of turns (each turn is a list of events) and records what it was sent."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.seen: list[list[dict]] = []

    def stream_chat(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        yield from self.turns.pop(0)


def make_agent(llm, max_steps=5):
    store = MemoryStore()
    texts = ["Ο κανονικός συντελεστής ΦΠΑ είναι 24%."]
    store.add_document("fpa.md", texts, llm.embed(texts))
    return Agent(llm, Toolbox(store, llm), max_steps)


def test_plain_answer_without_tools():
    llm = ScriptedLLM([[TextDelta("Γεια "), TextDelta("σου")]])
    events = list(make_agent(llm).run([{"role": "user", "content": "γεια"}]))
    assert [e["type"] for e in events] == ["token", "token", "done"]


def test_tool_call_then_answer():
    llm = ScriptedLLM(
        [
            [ToolCalls([ToolCall("c1", "calculate_income_tax", json.dumps({"income": 25000}))])],
            [TextDelta("Ο φόρος είναι 4.200 €.")],
        ]
    )
    events = list(make_agent(llm).run([{"role": "user", "content": "φόρος για 25000;"}]))
    assert events[0] == {"type": "tool_call", "name": "calculate_income_tax", "arguments": {"income": 25000}}
    assert events[-1]["type"] == "done"
    assert events[-1]["stats"]["model_calls"] == 2  # one step with a tool + the answer
    # The second model call saw the assistant's tool request and the tool's result
    second = llm.seen[1]
    assert second[-2]["role"] == "assistant" and second[-2]["tool_calls"][0]["id"] == "c1"
    assert (
        second[-1]["role"] == "tool" and json.loads(second[-1]["content"])["total_tax"] == 3683.0
    )  # wages: 4,200 - (777 - 260)


def test_provider_fields_of_a_tool_call_are_sent_back():
    # Gemini rejects the follow-up request if the thought_signature of its tool call is missing
    signature = {"extra_content": {"google": {"thought_signature": "abc"}}}
    llm = ScriptedLLM(
        [
            [ToolCalls([ToolCall("c1", "calculate_vat", json.dumps({"amount": 100}), extra=signature)])],
            [TextDelta("124 €")],
        ]
    )
    list(make_agent(llm).run([{"role": "user", "content": "ΦΠΑ για 100"}]))
    sent_call = llm.seen[1][-2]["tool_calls"][0]
    assert sent_call["extra_content"] == signature["extra_content"]


def test_search_sends_sources_to_the_frontend():
    llm = ScriptedLLM(
        [
            [ToolCalls([ToolCall("c1", "search_documents", json.dumps({"query": "ΦΠΑ"}))])],
            [TextDelta("Είναι 24% [1].")],
        ]
    )
    events = list(make_agent(llm).run([{"role": "user", "content": "Πόσος είναι ο ΦΠΑ;"}]))
    sources = next(e for e in events if e["type"] == "sources")["sources"]
    assert sources[0]["n"] == 1 and sources[0]["document"] == "fpa.md"


def test_bad_tool_arguments_go_back_to_the_model_as_an_error():
    llm = ScriptedLLM(
        [
            [ToolCalls([ToolCall("c1", "calculate_income_tax", json.dumps({"income": -5}))])],
            [TextDelta("Το εισόδημα δεν μπορεί να είναι αρνητικό.")],
        ]
    )
    list(make_agent(llm).run([{"role": "user", "content": "φόρος για -5"}]))
    assert "error" in json.loads(llm.seen[1][-1]["content"])


def test_step_limit_forces_a_final_answer():
    endless = [ToolCalls([ToolCall(f"c{i}", "search_documents", json.dumps({"query": "ΦΠΑ"}))]) for i in range(2)]
    llm = ScriptedLLM([[endless[0]], [endless[1]], [TextDelta("Τελική απάντηση.")]])
    events = list(make_agent(llm, max_steps=2).run([{"role": "user", "content": "ΦΠΑ;"}]))
    assert events[-2] == {"type": "token", "text": "Τελική απάντηση."}
    assert len(llm.seen) == 3


class BrokenEmbeddings(FakeLLM):
    def embed(self, texts):
        raise RuntimeError("429 quota exceeded")


def test_without_embeddings_the_search_falls_back_to_keywords():
    store = MemoryStore()
    texts = ["Ο κανονικός συντελεστής ΦΠΑ είναι 24%.", "Η δήλωση Ε1 υποβάλλεται στο myAADE."]
    store.add_document("docs.md", texts, FakeLLM().embed(texts))
    outcome = Toolbox(store, BrokenEmbeddings()).run("search_documents", json.dumps({"query": "συντελεστής ΦΠΑ"}))
    assert json.loads(outcome.content)[0]["text"] == texts[0]


class BrokenStore(MemoryStore):
    def keyword_search(self, query, k):
        raise RuntimeError("database down")


def test_when_every_search_fails_the_model_is_told_instead_of_crashing():
    outcome = Toolbox(BrokenStore(), BrokenEmbeddings()).run("search_documents", json.dumps({"query": "ΦΠΑ"}))
    assert "unavailable" in json.loads(outcome.content)["error"]
    assert outcome.sources == []


def test_a_chunk_found_twice_keeps_its_source_number():
    llm = ScriptedLLM(
        [
            [ToolCalls([ToolCall("c1", "search_documents", json.dumps({"query": "ΦΠΑ"}))])],
            [ToolCalls([ToolCall("c2", "search_documents", json.dumps({"query": "συντελεστής ΦΠΑ"}))])],
            [TextDelta("24% [1].")],
        ]
    )
    events = list(make_agent(llm).run([{"role": "user", "content": "ΦΠΑ;"}]))
    second_results = json.loads(llm.seen[2][-1]["content"])
    assert second_results[0]["source"] == 1  # same chunk, same number
    assert [e["type"] for e in events].count("sources") == 1  # nothing new the second time


def test_inheritance_tool_decides_the_category_itself():
    toolbox = Toolbox(MemoryStore(), FakeLLM())
    outcome = toolbox.run("calculate_inheritance_tax", json.dumps({"value": 120_000, "relationship": "uncle_aunt"}))
    result = json.loads(outcome.content)
    assert result["category"] == "B" and result["total_tax"] == 5_500


def test_sources_carry_the_document_title_and_link():
    from app.rag.store import SearchResult

    catalog = {"fpa.txt": {"title": "Κώδικας ΦΠΑ (ν. 5144/2024)", "url": "https://www.aade.gr/fpa.pdf"}}
    s = source_dict(1, SearchResult("fpa.txt", 0, "24%", 0.9), catalog)
    assert s["title"] == "Κώδικας ΦΠΑ (ν. 5144/2024)" and s["url"].endswith("fpa.pdf")
    unknown = source_dict(2, SearchResult("upload.pdf", 0, "x", 0.5), catalog)
    assert unknown["title"] == "upload.pdf" and unknown["url"] is None


def test_stats_add_up_the_tokens_of_every_model_call():
    from app.agent import Stats
    from app.llm import Usage

    stats = Stats()
    stats.add(Usage(100, 20))
    stats.add(Usage(300, 50))
    d = stats.as_dict()
    assert (d["prompt_tokens"], d["completion_tokens"]) == (400, 70)
