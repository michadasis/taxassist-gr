"""The tools the model may call: their descriptions (JSON Schema) and the code that runs them.

The model never runs anything itself. It only replies "please call calculate_income_tax with
{"income": 25000}". We check the arguments, run the real Python function, and send the result back
as a message with role "tool". The descriptions below are what the model reads to decide.
"""

import json
import logging
from dataclasses import asdict, dataclass, field

from pydantic import BaseModel, Field, ValidationError

from app.llm import LLM
from app.rag.store import SearchResult, VectorStore
from app.tools.tax import VAT_RATES, calculate_income_tax, calculate_vat

log = logging.getLogger("taxassist")


# Pydantic models validate what the model sent: wrong types or missing fields become a clear error
class SearchArgs(BaseModel):
    query: str = Field(min_length=2, description="What to look for, in Greek or English")


class IncomeTaxArgs(BaseModel):
    income: float = Field(ge=0, description="Yearly taxable income in euros")
    year: int = Field(default=2026, description="Tax year: 2025 or 2026")


class VatArgs(BaseModel):
    amount: float = Field(ge=0, description="Amount in euros")
    rate_name: str = Field(default="standard", description=f"One of {list(VAT_RATES)}")
    includes_vat: bool = Field(default=False, description="True if the amount already includes VAT")


def _schema(name: str, description: str, args: type[BaseModel]) -> dict:
    """OpenAI tool format. Pydantic writes the JSON Schema of the arguments for us."""
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": args.model_json_schema()},
    }


TOOL_DEFINITIONS = [
    _schema(
        "search_documents",
        "Search the knowledge base of Greek tax documents. Use it for any question about tax rules, "
        "deadlines, rates or procedures, before answering.",
        SearchArgs,
    ),
    _schema(
        "calculate_income_tax",
        "Calculate Greek income tax with the progressive scale for wage or pension income. "
        "Returns the tax per bracket. Use it instead of doing tax arithmetic yourself.",
        IncomeTaxArgs,
    ),
    _schema("calculate_vat", "Calculate Greek VAT (ΦΠΑ) for an amount: net, VAT and gross.", VatArgs),
]


@dataclass
class ToolOutcome:
    content: str  # what goes back to the model (JSON text)
    sources: list[SearchResult] = field(default_factory=list)  # for the citations in the UI


class Toolbox:
    def __init__(self, store: VectorStore, llm: LLM, top_k: int = 4):
        self.store = store
        self.llm = llm
        self.top_k = top_k

    def run(self, name: str, raw_arguments: str, source_offset: int = 0) -> ToolOutcome:
        """Never raises: errors go back to the model as text, so it can fix its call or explain.

        source_offset: how many sources the conversation already has, so citation numbers keep counting.
        """
        try:
            args = json.loads(raw_arguments or "{}")
            if name == "search_documents":
                return self._search(SearchArgs(**args), source_offset)
            if name == "calculate_income_tax":
                a = IncomeTaxArgs(**args)
                return ToolOutcome(json.dumps(asdict(calculate_income_tax(a.income, a.year)), ensure_ascii=False))
            if name == "calculate_vat":
                a = VatArgs(**args)
                return ToolOutcome(json.dumps(asdict(calculate_vat(a.amount, a.rate_name, a.includes_vat))))
            return ToolOutcome(json.dumps({"error": f"unknown tool {name}"}))
        except (json.JSONDecodeError, ValidationError, ValueError) as e:
            return ToolOutcome(json.dumps({"error": str(e)}, ensure_ascii=False))

    def _search(self, args: SearchArgs, offset: int) -> ToolOutcome:
        try:
            [query_vector] = self.llm.embed([args.query])
            results = self.store.search(query_vector, self.top_k)
        except Exception as e:  # provider down, quota used up, database unreachable...
            # The chat goes on: the model learns the search failed and can say so instead of guessing
            log.warning("search failed: %s", e)
            return ToolOutcome(json.dumps({"error": "document search is unavailable right now; tell the user"}))
        # Numbered so the model can cite them as [1], [2]...
        payload = [{"source": offset + i + 1, "document": r.document, "text": r.content} for i, r in enumerate(results)]
        return ToolOutcome(json.dumps(payload, ensure_ascii=False), sources=results)
