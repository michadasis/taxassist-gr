"""The only place that talks to an LLM provider.

We use the OpenAI Python SDK because almost every provider speaks the same "OpenAI-compatible" API:
OpenAI, Azure OpenAI (v1 endpoint), Google Gemini, Groq, Ollama, vLLM... Changing provider is changing
LLM_BASE_URL, LLM_API_KEY and the model names, not the code.

Everything else in the app depends on the small LLM Protocol below, not on the SDK, so tests can plug in
a fake model and nothing calls the network.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Protocol

from app.config import Settings


@dataclass
class TextDelta:
    """A few characters of the answer, as they arrive (streaming)"""

    text: str


@dataclass
class ToolCall:
    """The model asks us to run a function. `arguments` is a JSON string written by the model."""

    id: str
    name: str
    arguments: str
    # Provider-specific fields that must be sent back unchanged with the call. Gemini, for example,
    # adds a "thought_signature" and rejects the next request if it is missing.
    extra: dict = field(default_factory=dict)


@dataclass
class ToolCalls:
    """Sent once, at the end of a model turn, if the model wants tools instead of (or before) answering"""

    calls: list[ToolCall]


@dataclass
class Usage:
    """Tokens one model call used: what the provider bills. Sent at the end, if the provider reports it."""

    prompt_tokens: int
    completion_tokens: int


LLMEvent = TextDelta | ToolCalls | Usage


class LLM(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...
    def stream_chat(self, messages: list[dict], tools: list[dict]) -> Iterator[LLMEvent]: ...


class OpenAICompatibleLLM:
    def __init__(self, settings: Settings):
        from openai import OpenAI

        # A slow or failing provider should fail the request in reasonable time, not hang it
        self.client = OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url, timeout=60, max_retries=2)
        self.chat_model = settings.chat_model
        self.embedding_model = settings.embedding_model
        self.embedding_dimensions = settings.embedding_dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 64):  # providers limit how many texts fit in one request
            batch = texts[start : start + 64]
            extra = {"dimensions": self.embedding_dimensions} if self.embedding_dimensions else {}
            response = self.client.embeddings.create(model=self.embedding_model, input=batch, **extra)
            vectors.extend(item.embedding for item in response.data)
        return vectors

    def stream_chat(self, messages: list[dict], tools: list[dict]) -> Iterator[LLMEvent]:
        extra = {"tools": tools} if tools else {}  # some providers reject an empty tool list
        stream = self.client.chat.completions.create(
            model=self.chat_model,
            messages=messages,
            temperature=0.2,  # low: we want factual, repeatable answers, not creativity
            stream=True,
            stream_options={"include_usage": True},  # ask for the token counts in the last chunk
            **extra,
        )
        # Tool calls arrive in pieces too: the name in one chunk, the JSON arguments over many.
        # We glue the pieces together per tool call (`index`) and hand them over at the end.
        pending: dict[int, dict] = {}
        usage = None
        for chunk in stream:
            if getattr(chunk, "usage", None):
                usage = chunk.usage  # some providers repeat it on every chunk: keep the last one
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                yield TextDelta(delta.content)
            for tc in delta.tool_calls or []:
                index = tc.index if tc.index is not None else len(pending)
                slot = pending.setdefault(index, {"id": "", "name": "", "arguments": "", "extra": {}})
                slot["extra"].update(tc.model_extra or {})  # fields the SDK doesn't know, e.g. extra_content
                if tc.id:
                    slot["id"] = tc.id
                if tc.function and tc.function.name:
                    slot["name"] += tc.function.name
                if tc.function and tc.function.arguments:
                    slot["arguments"] += tc.function.arguments
        if pending:
            yield ToolCalls(
                [
                    ToolCall(
                        id=s["id"] or f"call_{uuid.uuid4().hex[:8]}",
                        name=s["name"],
                        arguments=s["arguments"] or "{}",
                        extra=s["extra"],
                    )
                    for _, s in sorted(pending.items())
                ]
            )
        if usage:
            yield Usage(usage.prompt_tokens or 0, usage.completion_tokens or 0)


OPENAI_COMPATIBLE = {"openai", "azure", "gemini", "groq", "ollama"}


def create_llm(settings: Settings) -> LLM:
    provider = settings.llm_provider.lower()
    if provider in OPENAI_COMPATIBLE:
        return OpenAICompatibleLLM(settings)
    if provider == "fake":
        from app.llm_fake import FakeLLM

        return FakeLLM()
    known = sorted(OPENAI_COMPATIBLE)
    raise ValueError(f"unknown LLM_PROVIDER '{settings.llm_provider}', use one of {known} or 'fake'")
