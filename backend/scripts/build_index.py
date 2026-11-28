"""Builds data/index from data/knowledge with the embedding model configured in .env.

    python scripts/build_index.py [--budget 700] [--batch 16 --pause 15]

Run it again whenever the documents, the chunk settings or the embedding model change.
Free API tiers allow only so many requests per minute (and per day), so every embedding is also saved
in a cache file as soon as it arrives: if the run stops halfway, the next run continues from there.
"""

import hashlib
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.llm import create_llm  # noqa: E402
from app.rag.index import build_index  # noqa: E402

log = logging.getLogger("build_index")


class BudgetExceeded(RuntimeError):
    pass


class CachedPatientLLM:
    """Embeds through the real model, but skips texts already in the cache and waits on rate limits.

    budget: how many NEW embeddings this run may request. The free Gemini tier allows 1,000 a day per model,
    and the live site needs some of them for questions, so a run never takes them all.
    """

    def __init__(self, llm, cache_file: Path, model: str, dimensions: int | None, budget: int):
        self.llm = llm
        self.budget = budget
        self.cache_file = cache_file
        self.prefix = f"{model}|{dimensions}|"
        self.cache: dict[str, list[float]] = {}
        if cache_file.exists():
            for line in cache_file.read_text(encoding="utf-8").splitlines():
                key, vector = json.loads(line)
                self.cache[key] = vector
        log.info("%d embeddings in the cache", len(self.cache))

    def key(self, text: str) -> str:
        return hashlib.sha1((self.prefix + text).encode("utf-8")).hexdigest()

    def embed(self, texts: list[str]) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if self.key(t) not in self.cache]
        if len(missing) > self.budget:
            raise BudgetExceeded(f"needs {len(missing)} new embeddings, {self.budget} left in this run's budget")
        self.budget -= len(missing)
        for start in range(0, len(missing), self.batch):
            if start:
                time.sleep(self.pause)  # free tiers also limit tokens per minute: long chunks need slower batches
            batch = missing[start : start + self.batch]
            for attempt in range(10):
                try:
                    vectors = self.llm.embed(batch)
                    break
                except Exception as e:  # rate limits and network hiccups
                    wait = min(20 * (attempt + 1), 120)
                    log.warning("embedding failed (%s: %s), retrying in %ds", type(e).__name__, str(e)[:120], wait)
                    time.sleep(wait)
            else:
                raise RuntimeError("embedding kept failing; run the script again later, the cache keeps the progress")
            with open(self.cache_file, "a", encoding="utf-8") as f:
                for text, vector in zip(batch, vectors, strict=True):
                    self.cache[self.key(text)] = vector
                    f.write(json.dumps([self.key(text), vector]) + "\n")
            log.info("  %d/%d new embeddings", min(start + self.batch, len(missing)), len(missing))
        return [self.cache[self.key(t)] for t in texts]


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("httpx", "httpx2", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    s = Settings()
    started = time.time()
    index_dir = Path(s.index_dir)
    index_dir.mkdir(parents=True, exist_ok=True)

    def option(name: str, default: float) -> float:
        return float(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default

    budget = int(option("--budget", 700))
    cache = index_dir / "embed-cache.jsonl"
    llm = CachedPatientLLM(create_llm(s), cache, s.embedding_model, s.embedding_dimensions, budget)
    llm.batch, llm.pause = int(option("--batch", 64)), option("--pause", 0)
    count = build_index(
        Path(s.knowledge_dir),
        index_dir,
        llm,
        s.embedding_model,
        s.embedding_dimensions,
        s.chunk_size,
        s.chunk_overlap,
    )
    print(f"{count} chunks embedded with {s.embedding_model} in {time.time() - started:.0f}s -> {index_dir}")


if __name__ == "__main__":
    main()
