"""Embedding providers (roadmap V02–V05).

One protocol, two implementations: local sentence-transformers models
(BGE-M3, multilingual-E5, Qwen3-Embedding) and any OpenAI-compatible
`/embeddings` endpoint (a hosted API, llama.cpp, vLLM, TEI). Heavy imports
are lazy so the API and offline commands start without torch.
"""
import hashlib
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from app.core.data_config import DatasetSettings


class Embedder(Protocol):
    name: str
    dimensions: int

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


@dataclass(frozen=True)
class ModelPreset:
    model: str
    dimensions: int
    max_tokens: int
    query_prefix: str = ""
    document_prefix: str = ""


# Candidates for V01; numbers are each model card's documented limits.
PRESETS = {
    "bge-m3": ModelPreset("BAAI/bge-m3", 1024, 8192),
    "e5-small": ModelPreset("intfloat/multilingual-e5-small", 384, 512, "query: ", "passage: "),
    "e5-base": ModelPreset("intfloat/multilingual-e5-base", 768, 512, "query: ", "passage: "),
    "e5-large": ModelPreset("intfloat/multilingual-e5-large-instruct", 1024, 512,
                            "Instruct: Retrieve Tunisian legal provisions that answer the question\nQuery: "),
    "qwen3-0.6b": ModelPreset("Qwen/Qwen3-Embedding-0.6B", 1024, 8192,
                              "Instruct: Retrieve Tunisian legal provisions that answer the question\nQuery:"),
}


def local_model(name: str) -> str:
    """The copy on the project disk when there is one, else the Hugging Face name."""
    path = DatasetSettings().LEGAL_DATASET_PATH.parent / "experiments/v8-models" / name.rsplit("/", 1)[-1]
    return str(path) if (path / "config.json").exists() else name


class SentenceTransformerEmbedder:
    def __init__(self, preset: ModelPreset, device: str | None = None, batch_size: int = 16, max_tokens: int | None = None):
        from sentence_transformers import SentenceTransformer  # optional dependency: requirements-ml.txt

        self.preset = preset
        self.name = preset.model
        self.dimensions = preset.dimensions
        self.batch_size = batch_size
        kwargs = {"model_kwargs": {"dtype": "float16"}} if device == "cuda" else {}
        self.model = SentenceTransformer(local_model(preset.model), device=device, **kwargs)
        # V04: long legal articles are truncated by the tokenizer, not by characters.
        self.model.max_seq_length = min(max_tokens or preset.max_tokens, preset.max_tokens)

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return self.model.encode(
            [self.preset.document_prefix + t for t in texts], batch_size=self.batch_size,
            normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False,
        ).astype(np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return self.model.encode(
            [self.preset.query_prefix + text], normalize_embeddings=True, convert_to_numpy=True,
        )[0].astype(np.float32)


class OpenAICompatibleEmbedder:
    def __init__(self, model: str, dimensions: int, base_url: str, api_key: str = "unused", query_prefix: str = ""):
        from openai import OpenAI

        self.name = model
        self.dimensions = dimensions
        self.query_prefix = query_prefix
        self.client = OpenAI(base_url=base_url, api_key=api_key)

    def _embed(self, texts: Sequence[str]) -> np.ndarray:
        response = self.client.embeddings.create(model=self.name, input=list(texts))
        vectors = np.array([item.embedding for item in response.data], dtype=np.float32)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True).clip(min=1e-12)

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(texts)

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed([self.query_prefix + text])[0]


class CachedEmbedder:
    """V05: SQLite cache keyed by (model, text hash). Re-runs, resumed jobs and
    benchmark repeats never pay for the same text twice."""

    def __init__(self, embedder: Embedder, path: Path):
        self.embedder = embedder
        self.name = embedder.name
        self.dimensions = embedder.dimensions
        path.parent.mkdir(parents=True, exist_ok=True)
        # Callers embed one batch at a time, each in a worker thread.
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS vectors (model TEXT, digest TEXT, vector BLOB, PRIMARY KEY (model, digest))")

    @staticmethod
    def digest(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        digests = [self.digest(t) for t in texts]
        found: dict[str, np.ndarray] = {}
        for start in range(0, len(digests), 500):
            chunk = digests[start:start + 500]
            rows = self.db.execute(
                f"SELECT digest, vector FROM vectors WHERE model = ? AND digest IN ({','.join('?' * len(chunk))})",
                [self.name, *chunk],
            )
            found |= {d: np.frombuffer(v, dtype=np.float32) for d, v in rows}
        missing = [i for i, d in enumerate(digests) if d not in found]
        if missing:
            vectors = self.embedder.embed_documents([texts[i] for i in missing])
            self.db.executemany(
                "INSERT OR REPLACE INTO vectors VALUES (?, ?, ?)",
                [(self.name, digests[i], v.astype(np.float32).tobytes()) for i, v in zip(missing, vectors)],
            )
            self.db.commit()
            found |= {digests[i]: v for i, v in zip(missing, vectors)}
        return np.stack([found[d] for d in digests]) if digests else np.zeros((0, self.dimensions), np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        return self.embedder.embed_query(text)


def create_embedder(spec: str, device: str | None = None, cache: Path | None = None, batch_size: int = 16) -> Embedder:
    """`e5-small`, `bge-m3`, … or `openai:<model>@<base_url>#<dimensions>`."""
    if spec.startswith("openai:"):
        model, _, rest = spec[len("openai:"):].partition("@")
        base_url, _, dims = rest.partition("#")
        import os
        embedder: Embedder = OpenAICompatibleEmbedder(model, int(dims), base_url, os.environ.get("EMBEDDINGS_API_KEY", "unused"))
    else:
        embedder = SentenceTransformerEmbedder(PRESETS[spec], device=device, batch_size=batch_size, max_tokens=512)
    return CachedEmbedder(embedder, cache) if cache else embedder
