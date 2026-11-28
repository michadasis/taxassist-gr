"""All settings come from environment variables (or a .env file), never from the code.

That way the same code runs on a laptop, in Docker and in the cloud: only the environment changes.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # "openai" = any OpenAI-compatible API (OpenAI, Azure OpenAI, Gemini, Groq, Ollama...)
    # "fake"   = no network at all: for tests and for trying the app without an API key
    llm_provider: str = "fake"
    llm_base_url: str | None = None  # e.g. https://generativelanguage.googleapis.com/v1beta/openai/
    llm_api_key: str | None = None
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"

    # "memory" = a list in RAM (quick start), "postgres" = PostgreSQL with pgvector (Docker)
    vector_store: str = "memory"
    database_url: str = "postgresql://taxassist:taxassist@localhost:5432/taxassist"

    knowledge_dir: str = "data/knowledge"  # loaded at startup when the store is empty
    chunk_size: int = 800  # characters per chunk
    chunk_overlap: int = 150
    top_k: int = 4  # how many chunks a search returns
    max_agent_steps: int = 5  # safety limit for the tool-calling loop
    cors_origins: list[str] = ["http://localhost:4200"]


@lru_cache
def get_settings() -> Settings:
    """One Settings object for the whole app (read the environment once)."""
    return Settings()
