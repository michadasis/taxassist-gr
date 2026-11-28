"""Example questions for the home screen, different on every visit.

Two kinds, so every suggestion is something the assistant can really answer:
- From the documents: random passages of the knowledge base, and the LLM writes for each one a question that
  the passage answers. One LLM call makes a pool of questions; the pool is reused for a while, so page views
  don't spend the API quota.
- Calculations: a template filled with random numbers, answered by the tax tools.
If the LLM fails, only template questions are shown.
"""

import json
import logging
import random
import re
import threading
import time

from app.llm import LLM, TextDelta
from app.rag.store import MemoryStore, VectorStore

log = logging.getLogger("taxassist")
POOL_SIZE = 9
POOL_TTL = 30 * 60  # seconds before a new pool is generated

PROMPT = """Below are {n} passages from Greek tax law and AADE guidance, numbered.
For each passage write ONE question in Greek that an ordinary taxpayer or accountant might ask and that the
passage clearly answers. Keep each question under 15 words, natural and specific, without article numbers.
Reply with only a JSON array of {n} strings, in the same order as the passages.

{passages}"""


def calculation_question(rng: random.Random) -> str:
    """A question with random numbers, answered by calculate_income_tax, calculate_inheritance_tax or calculate_vat"""
    kind = rng.choice(["income", "income_family", "inheritance", "parental", "vat"])
    if kind == "income":
        income = rng.randrange(12, 90) * 1_000
        return f"Πόσος είναι ο φόρος εισοδήματος για {income:,} € το 2026;".replace(",", ".")
    if kind == "income_family":
        income, age = rng.randrange(15, 45) * 1_000, rng.randrange(23, 45)
        children = rng.choice(["ένα παιδί", "δύο παιδιά", "τρία παιδιά", "τέσσερα παιδιά"])
        return f"Είμαι {age} ετών με {children} και εισόδημα {income:,} €. Πόσο φόρο πληρώνω το 2026;".replace(",", ".")
    if kind == "inheritance":
        who = rng.choice(["τον πατέρα μου", "τη γιαγιά μου", "τον θείο μου", "τον αδελφό μου", "έναν φίλο μου"])
        value = rng.randrange(5, 80) * 10_000
        return f"Κληρονομώ {value:,} € από {who}. Πόσος είναι ο φόρος κληρονομιάς;".replace(",", ".")
    if kind == "parental":
        value = rng.randrange(10, 120) * 10_000
        return f"Γονική παροχή ακινήτου {value:,} € στο παιδί μου: πληρώνει φόρο;".replace(",", ".")
    amount = rng.randrange(50, 5_000) * 10
    return f"Πόσο ΦΠΑ περιέχει ένα τιμολόγιο {amount:,} € με ΦΠΑ 24%;".replace(",", ".")


class Suggestions:
    def __init__(self, store: VectorStore, llm: LLM, rng: random.Random | None = None):
        self.store, self.llm = store, llm
        self.rng = rng or random.Random()
        self.pool: list[str] = []
        self.made_at = 0.0
        self.lock = threading.Lock()

    def get(self, n: int = 4) -> list[str]:
        """n questions: n-1 from the documents (when available) and one calculation, shuffled"""
        with self.lock:
            if not self.pool or time.time() - self.made_at > POOL_TTL:
                self.pool = self._from_documents(POOL_SIZE)
                self.made_at = time.time()
            picked = self.rng.sample(self.pool, min(n - 1, len(self.pool)))
        while len(picked) < n:
            question = calculation_question(self.rng)
            if question not in picked:
                picked.append(question)
        self.rng.shuffle(picked)
        return picked

    def _from_documents(self, n: int) -> list[str]:
        passages = self._random_passages(n)
        if not passages:
            return []
        numbered = "\n\n".join(f"[{i + 1}] {p[:1200]}" for i, p in enumerate(passages))
        try:
            text = "".join(
                e.text
                for e in self.llm.stream_chat(
                    [{"role": "user", "content": PROMPT.format(n=len(passages), passages=numbered)}], []
                )
                if isinstance(e, TextDelta)
            )
            match = re.search(r"\[.*\]", text, re.S)
            questions = json.loads(match.group(0)) if match else []
            return [q.strip() for q in questions if isinstance(q, str) and 10 < len(q.strip()) < 160]
        except Exception as e:
            log.warning("could not generate suggestions: %s", e)
            return []

    def _random_passages(self, n: int) -> list[str]:
        """Random chunks with real content, from as many different documents as possible"""
        if not isinstance(self.store, MemoryStore):
            return []  # the Postgres store has no cheap "random chunk"; template questions only
        by_document: dict[int, list[str]] = {}
        for c in self.store._chunks:
            # Skip short pieces and tables of contents (many "Άρθρο" headings in one chunk)
            if len(c.content) > 600 and c.content.count("Άρθρο ") < 6:
                by_document.setdefault(c.doc_id, []).append(c.content)
        documents = list(by_document.values())
        self.rng.shuffle(documents)
        passages = [self.rng.choice(chunks) for chunks in documents[:n]]
        while len(passages) < n and documents:
            passages.append(self.rng.choice(self.rng.choice(documents)))
        return passages
