"""The shapes of the JSON that goes in and out of the API.

FastAPI validates every request against these (wrong shape = automatic 422 error) and uses them
to write the OpenAPI documentation at /docs.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    # The frontend sends the whole conversation each time: the server keeps no chat state (stateless)
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)


class FeedbackIn(BaseModel):
    """👍 or 👎 on one answer. The bad ones become new questions for the evaluation set (scripts/eval.py)."""

    rating: Literal["up", "down"]
    question: str = Field(min_length=1, max_length=4000)
    answer: str = Field(max_length=20000)
    tools: list[str] = Field(default_factory=list, max_length=20)
    comment: str = Field(default="", max_length=1000)


class DocumentOut(BaseModel):
    id: int
    name: str
    chunks: int
    created_at: datetime
    title: str | None = None  # from the document's own header, e.g. the law and its version
    url: str | None = None  # the official PDF


class HealthOut(BaseModel):
    status: str
    llm_provider: str
    vector_store: str
    chunks: int
    read_only: bool
