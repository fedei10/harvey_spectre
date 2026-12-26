"""Cross-encoder rerankers (roadmap R01, R03). Lazy imports: optional
dependency in requirements-ml.txt."""
from collections.abc import Sequence
from typing import Protocol

from app.infrastructure.embeddings import local_model

RERANKER_PRESETS = {
    "bge-reranker-v2-m3": "BAAI/bge-reranker-v2-m3",            # multilingual, 568M, best quality
    "mmarco-minilm": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",  # multilingual, 118M, CPU-friendly
}


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: Sequence[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, model: str, device: str | None = None, batch_size: int = 16, max_length: int = 512):
        from sentence_transformers import CrossEncoder

        self.name = RERANKER_PRESETS.get(model, model)
        self.batch_size = batch_size
        kwargs = {"model_kwargs": {"dtype": "float16"}} if device == "cuda" else {}
        self.model = CrossEncoder(local_model(self.name), device=device, max_length=max_length, **kwargs)

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        # R03: one batched forward pass per `batch_size` pairs.
        return self.model.predict([(query, t) for t in texts], batch_size=self.batch_size).tolist()
