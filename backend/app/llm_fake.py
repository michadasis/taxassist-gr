"""A fake LLM that needs no network and no API key.

It exists for two reasons: the tests must not depend on a paid, slow, non-deterministic service,
and anyone can run the whole app (upload, search, tools, streaming) before getting an API key.

- embed(): "feature hashing". Every word is hashed to one of 512 positions of the vector, so texts that
  share words get similar vectors. Real embeddings understand meaning (synonyms, other languages);
  this only matches words, but it is deterministic and good enough to test the pipeline.
- stream_chat(): simple rules instead of a model: numbers + "φόρο" -> income tax tool,
  "ΦΠΑ" -> VAT tool, anything else -> search. Then it writes an answer from the tool results.
"""

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Iterator

from app.llm import LLMEvent, TextDelta, ToolCall, ToolCalls

DIM = 512


def normalize(text: str) -> str:
    """Lowercase, no Greek accents: "Φόρος" and "φορος" become the same word"""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn")


def words(text: str) -> list[str]:
    return re.findall(r"\w+", normalize(text))


class FakeLLM:
    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            v = [0.0] * DIM
            for w in words(text):
                # The first 5 letters only: a crude way to match "φορος", "φορου", "φορολογια"
                h = int(hashlib.md5(w[:5].encode()).hexdigest(), 16)
                v[h % DIM] += 1.0 if (h >> 9) % 2 else -1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            vectors.append([x / norm for x in v])
        return vectors

    def stream_chat(self, messages: list[dict], tools: list[dict]) -> Iterator[LLMEvent]:
        last = messages[-1]
        if last["role"] == "user" and tools:
            yield ToolCalls([self._choose_tool(last["content"])])
            return
        yield from self._stream(self._answer(messages))

    def _choose_tool(self, question: str) -> ToolCall:
        q = normalize(question)
        amount = _first_amount(question)
        year = 2025 if "2025" in q else 2026
        if amount is not None and ("φπα" in q or "vat" in q):
            args = {"amount": amount, "includes_vat": "με φπα" in q or "μαζι" in q}
            return ToolCall("call_fake_vat", "calculate_vat", json.dumps(args))
        if amount is not None and ("φορ" in q or "tax" in q):
            return ToolCall("call_fake_tax", "calculate_income_tax", json.dumps({"income": amount, "year": year}))
        return ToolCall("call_fake_search", "search_documents", json.dumps({"query": question}, ensure_ascii=False))

    def _answer(self, messages: list[dict]) -> str:
        results = [m for m in messages if m["role"] == "tool"]
        if not results:
            return "Δεν έχω εργαλεία σε αυτή τη λειτουργία. (Fake LLM)"
        data = json.loads(results[-1]["content"])
        if isinstance(data, dict) and "error" in data:
            return f"Δεν μπόρεσα να το υπολογίσω: {data['error']}"
        if isinstance(data, dict) and "total_tax" in data:
            lines = [f"- {b['taxed_amount']:,.0f} € × {b['rate']:.0%} = {b['tax']:,.2f} €" for b in data["brackets"]]
            return (
                f"Για εισόδημα {data['income']:,.0f} € (φορολογικό έτος {data['year']}), ο φόρος με την κλίμακα "
                f"είναι **{data['total_tax']:,.2f} €** (πραγματικός συντελεστής {data['effective_rate']:.1%}).\n\n"
                + "\n".join(lines)
                + "\n\nΧωρίς τη μείωση φόρου και τις ειδικές περιπτώσεις. Επιβεβαίωσε με λογιστή."
            )
        if isinstance(data, dict) and "vat" in data:
            return (
                f"Καθαρό ποσό {data['net']:,.2f} €, ΦΠΑ {data['rate']:.0%} = {data['vat']:,.2f} €, "
                f"σύνολο **{data['gross']:,.2f} €**."
            )
        if isinstance(data, list) and data:
            best = data[0]
            excerpt = best["text"][:400].rsplit(" ", 1)[0]
            return (
                f"Από τα έγγραφα ({best['document']}):\n\n{excerpt}… [{best['source']}]\n\n"
                "(Fake LLM: δείχνω το πιο σχετικό απόσπασμα. Με πραγματικό μοντέλο, η απάντηση γράφεται από αυτό.)"
            )
        return "Δεν βρήκα κάτι σχετικό στα έγγραφα."

    @staticmethod
    def _stream(text: str) -> Iterator[TextDelta]:
        # Word by word, like a real model streams tokens
        for piece in re.findall(r"\S+\s*", text):
            yield TextDelta(piece)


def _first_amount(text: str) -> float | None:
    """'25.000€' or '25000' or '25,5' -> number. Greek style: dot for thousands, comma for decimals."""
    match = re.search(r"\d[\d.]*(?:,\d+)?", text.replace(" ", ""))
    if not match:
        return None
    raw = match.group(0)
    if re.fullmatch(r"20\d\d", raw):  # a year, not an amount: look for another number
        rest = text.replace(raw, " ", 1)
        return _first_amount(rest) if rest != text else None
    return float(raw.replace(".", "").replace(",", "."))
