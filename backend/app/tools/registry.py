"""The tools the model may call: their descriptions (JSON Schema) and the code that runs them.

The model never runs anything itself. It only replies "please call calculate_income_tax with
{"income": 25000}". We check the arguments, run the real Python function, and send the result back
as a message with role "tool". The descriptions below are what the model reads to decide.
"""

import json
import logging
from dataclasses import asdict, dataclass, field
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.llm import LLM
from app.rag.keyword import reciprocal_rank_fusion
from app.rag.store import SearchResult, VectorStore
from app.tools.tax import (
    VAT_RATES,
    calculate_income_tax,
    calculate_inheritance_tax,
    calculate_vat,
    category_of,
    income_tax_scale,
)

log = logging.getLogger("taxassist")


# Pydantic models validate what the model sent: wrong types or missing fields become a clear error
class SearchArgs(BaseModel):
    query: str = Field(min_length=2, description="What to look for, in Greek or English")


class IncomeTaxArgs(BaseModel):
    income: float = Field(ge=0, description="Yearly taxable income in euros")
    year: int = Field(default=2026, description="Tax year: 2025 or 2026")
    children: int = Field(default=0, ge=0, le=20, description="Number of dependent children (lower rates from 2026)")
    age: int | None = Field(default=None, ge=15, le=120, description="Age of the taxpayer, if known")
    income_type: Literal["wages", "pension", "agriculture", "business"] = Field(
        default="wages",
        description="wages (salary), pension, agriculture (professional farmer) or business (freelancer, "
        "self-employed). Decides the tax reduction of art. 16; ask or say which you assumed.",
    )


class ScaleArgs(BaseModel):
    year: int = Field(default=2026, description="Tax year: 2025 or 2026")
    children: int = Field(default=0, ge=0, le=20, description="Number of dependent children")
    age: int | None = Field(default=None, ge=15, le=120, description="Age of the taxpayer, if known")


class InheritanceArgs(BaseModel):
    value: float = Field(ge=0, description="Taxable value received, in euros")
    relationship: Literal[
        "spouse",
        "civil_partner",
        "child",
        "grandchild",
        "parent",
        "great_grandchild",
        "grandparent",
        "sibling",
        "nephew_niece",
        "uncle_aunt",
        "step_parent",
        "step_child",
        "child_in_law",
        "parent_in_law",
        "cousin",
        "other_relative",
        "unrelated",
    ] = Field(description="What the RECEIVER is to the deceased or giver: e.g. the deceased's uncle_aunt, child...")
    kind: str = Field(
        default="inheritance",
        description="inheritance; gift; parental (parental benefit or gift to category A, 800,000 tax-free); "
        "cash_gift (cash gift, separate rate)",
    )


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
        "Calculate Greek income tax with the progressive scale (wages, pensions, business and agricultural "
        "profits), including the 2026 lower rates for children and young people and the tax reduction of "
        "art. 16. Returns the tax per bracket, the reduction and the tax to pay. "
        "Use it instead of doing tax arithmetic yourself.",
        IncomeTaxArgs,
    ),
    _schema(
        "get_income_tax_scale",
        "The official income tax scale (brackets and rates) of a year, optionally with the lower rates for "
        "children and young people. Use it when asked which rates or which scale apply.",
        ScaleArgs,
    ),
    _schema(
        "calculate_inheritance_tax",
        "Calculate Greek inheritance, gift, parental benefit or cash gift tax (δωρεά / γονική παροχή χρημάτων) with "
        "the official scales and rates of the Property Tax Code (ν. 5219/2025, art. 78, 79, 98). Use it for any "
        "amount of such tax, even when the rate is flat, as for cash gifts.",
        InheritanceArgs,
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

    def run(self, name: str, raw_arguments: str, known: list[SearchResult] | None = None) -> ToolOutcome:
        """Never raises: errors go back to the model as text, so it can fix its call or explain.

        known: the sources the conversation already has. A chunk found again keeps its number [n];
        new chunks are appended to it and get the next numbers.
        """
        try:
            args = json.loads(raw_arguments or "{}")
            if name == "search_documents":
                return self._search(SearchArgs(**args), known if known is not None else [])
            if name == "calculate_income_tax":
                a = IncomeTaxArgs(**args)
                result = calculate_income_tax(a.income, a.year, a.children, a.age, a.income_type)
                return ToolOutcome(json.dumps(asdict(result), ensure_ascii=False))
            if name == "get_income_tax_scale":
                a = ScaleArgs(**args)
                return ToolOutcome(json.dumps(income_tax_scale(a.year, a.children, a.age), ensure_ascii=False))
            if name == "calculate_inheritance_tax":
                a = InheritanceArgs(**args)
                # The category of art. 78 is decided by code, not by the model: it is a legal rule
                result = calculate_inheritance_tax(a.value, category_of(a.relationship), a.kind)
                return ToolOutcome(json.dumps(asdict(result), ensure_ascii=False))
            if name == "calculate_vat":
                a = VatArgs(**args)
                return ToolOutcome(json.dumps(asdict(calculate_vat(a.amount, a.rate_name, a.includes_vat))))
            return ToolOutcome(json.dumps({"error": f"unknown tool {name}"}))
        except (json.JSONDecodeError, ValidationError, ValueError) as e:
            return ToolOutcome(json.dumps({"error": str(e)}, ensure_ascii=False))

    def _search(self, args: SearchArgs, known: list[SearchResult]) -> ToolOutcome:
        """Hybrid search: meaning (embeddings) + exact words (BM25), merged by rank.

        If the embedding API fails (provider down, daily quota used up), keyword search still answers.
        Only if both fail does the model hear that search is unavailable.
        """
        rankings = []
        try:
            [query_vector] = self.llm.embed([args.query])
            rankings.append(self.store.search(query_vector, self.top_k * 2))
        except Exception as e:
            log.warning("vector search failed, using keywords only: %s", e)
        try:
            rankings.append(self.store.keyword_search(args.query, self.top_k * 2))
        except Exception as e:
            log.warning("keyword search failed: %s", e)
        if not rankings:
            # The chat goes on: the model learns the search failed and can say so instead of guessing
            return ToolOutcome(json.dumps({"error": "document search is unavailable right now; tell the user"}))
        results = reciprocal_rank_fusion(rankings, key=lambda r: (r.document, r.position), k=self.top_k)
        # Numbered so the model can cite them as [1], [2]...; a chunk already found keeps its number
        numbers = {(s.document, s.position): i + 1 for i, s in enumerate(known)}
        new = [r for r in results if (r.document, r.position) not in numbers]
        for r in new:
            known.append(r)
            numbers[(r.document, r.position)] = len(known)
        payload = [
            {"source": numbers[(r.document, r.position)], "document": r.document, "text": r.content} for r in results
        ]
        return ToolOutcome(json.dumps(payload, ensure_ascii=False), sources=new)
