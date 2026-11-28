"""All settings come from environment variables (or a .env file), never from the code.

That way the same code runs on a laptop, in Docker and in the cloud: only the environment changes.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # The .env can sit next to the backend or at the root of the repo (where docker compose reads it)
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore")

    # Any OpenAI-compatible API: "openai", "azure", "gemini", "groq", "ollama" (all use the same client)
    # "fake" = no network at all: for tests and for trying the app without an API key
    llm_provider: str = "fake"
    llm_base_url: str | None = None  # e.g. https://generativelanguage.googleapis.com/v1beta/openai/
    llm_api_key: str | None = None
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int | None = None  # shorter vectors if the model supports it (e.g. 768); None = default

    # "memory" = a list in RAM (quick start), "postgres" = PostgreSQL with pgvector (Docker)
    vector_store: str = "memory"
    database_url: str = "postgresql://taxassist:taxassist@localhost:5432/taxassist"

    # Loaded at startup when the store is empty. Found next to the code, wherever the app is started from.
    knowledge_dir: str = str(Path(__file__).resolve().parent.parent / "data" / "knowledge")
    chunk_size: int = 2000  # characters per chunk: law articles are long, and fewer chunks = fewer API calls
    chunk_overlap: int = 250
    top_k: int = 8  # how many chunks a search returns
    # Embeddings computed ahead of time by scripts/build_index.py, loaded instead of embedding the folder
    index_dir: str = str(Path(__file__).resolve().parent.parent / "data" / "index")
    max_agent_steps: int = 5  # safety limit for the tool-calling loop
    cors_origins: list[str] = ["http://localhost:4200"]

    # For a public demo: no uploads or deletes, and a limit on chat requests per client per minute (0 = none)
    read_only: bool = False
    # 👍/👎 on answers, one JSON line each (not written in read_only mode: there they only go to the log)
    feedback_file: str = str(Path(__file__).resolve().parent.parent / "data" / "feedback.jsonl")
    chat_rate_limit: int = 0


@lru_cache
def get_settings() -> Settings:
    """One Settings object for the whole app (read the environment once)."""
    return Settings()
