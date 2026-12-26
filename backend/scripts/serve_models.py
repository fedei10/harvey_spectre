"""Embedding and reranking models for hybrid search, on the host's GPU.

    PYTHONPATH=. venv/bin/python -m scripts.serve_models --model bge-m3 [--reranker mmarco-minilm]

The API calls it through MODEL_SERVER_URL and falls back to lexical search
when it is down, so torch stays out of the backend image. Needs requirements-ml.txt.
"""
import argparse
import threading

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.infrastructure.embeddings import PRESETS, SentenceTransformerEmbedder
from app.infrastructure.rerankers import CrossEncoderReranker


class Query(BaseModel):
    query: str = Field(min_length=1, max_length=2000)


class Pairs(Query):
    texts: list[str] = Field(max_length=100)


def create_app(embedder, reranker=None) -> FastAPI:
    app = FastAPI(title="9anounji models")
    lock = threading.Lock()  # one GPU: requests take turns

    @app.get("/health")
    def health():
        return {"embedder": embedder.name, "reranker": reranker and reranker.name}

    @app.post("/embed")
    def embed(body: Query):
        with lock:
            return {"vector": embedder.embed_query(body.query).tolist()}

    @app.post("/rerank")
    def rerank(body: Pairs):
        if reranker is None:
            raise HTTPException(503, "No reranker loaded")
        with lock:
            return {"scores": reranker.score(body.query, body.texts) if body.texts else []}

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", choices=PRESETS, default="bge-m3")
    parser.add_argument("--reranker")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--port", type=int, default=8011)
    args = parser.parse_args()
    reranker = CrossEncoderReranker(args.reranker, args.device) if args.reranker else None
    uvicorn.run(create_app(SentenceTransformerEmbedder(PRESETS[args.model], args.device, max_tokens=512), reranker),
                host="127.0.0.1", port=args.port)
