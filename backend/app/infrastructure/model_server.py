"""Client of scripts/serve_models.py: an embedder and a reranker without torch or numpy."""
from collections.abc import Sequence

import httpx


class RemoteModels:
    def __init__(self, base_url: str, timeout: float = 3.0, transport: httpx.BaseTransport | None = None):
        self.client = httpx.Client(base_url=base_url, timeout=timeout, trust_env=False, transport=transport)

    def _post(self, path: str, body: dict) -> dict:
        response = self.client.post(path, json=body)
        response.raise_for_status()
        return response.json()

    def embed_query(self, text: str) -> list[float]:
        return self._post("/embed", {"query": text})["vector"]

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        return self._post("/rerank", {"query": query, "texts": list(texts)})["scores"]
