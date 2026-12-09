from app.api.auth import require_admin
from fastapi import Depends, APIRouter, HTTPException , Request
from openai import OpenAIError, APITimeoutError
import groq
from app.infrastructure.providers.groq import test_groq_connection

from app.infrastructure.providers.codecraft import get_models


router = APIRouter(prefix="/health", tags=["Health"], dependencies=[Depends(require_admin)])


@router.get("/GROQ")
def check_groq_connection():
    try:
        return {"status": test_groq_connection()}
    except ValueError as exc:
        raise HTTPException(503, "GROQ_API_KEY is not configured.") from exc
    except groq.AuthenticationError as exc:
        raise HTTPException(503, "Groq rejected the configured API key.") from exc
    except groq.RateLimitError as exc:
        raise HTTPException(503, "Groq rate limit or quota exceeded.") from exc
    except groq.APITimeoutError as exc:
        raise HTTPException(504, "Groq request timed out.") from exc
    except groq.GroqError as exc:
        raise HTTPException(502, "Groq connection test failed.") from exc


def _fetch_models():
    try:
        return get_models()
    except ValueError as exc:
        raise HTTPException(503, "OPENAI_API_KEY is not configured.") from exc
    except APITimeoutError as exc:
        raise HTTPException(504, "CodeCraft request timed out.") from exc
    except OpenAIError as exc:
        raise HTTPException(502, "CodeCraft models request failed.") from exc


@router.get("/CODE_CRAFT")
def check_codecraft_api_key():
    _fetch_models()
    return {"status": "CodeCraft connection successful."}


@router.get("/CODE_CRAFT/GET_MODELS")
def get_codecraft_models():
    return {"status": "success", "models": _fetch_models()}



@router.get("/elasticsearch")
async def check_elasticsearch(request: Request):

    client = request.app.state.elasticsearch

    try:
        info = await client.info()
        health = await client.cluster.health()

        return {
            "status": "connected",
            "version": info["version"]["number"],
            "cluster": info["cluster_name"],
            "cluster_health": health["status"],
        }

    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Elasticsearch is unavailable.",
        ) from exc




@router.get("/retrieval")
def retrieval_health(request: Request):
    """Phase XI observability: search latency, errors, circuit and cache state."""
    metrics = getattr(request.app.state, "retrieval_metrics", None)
    if metrics is None:
        raise HTTPException(503, "Legal retrieval is not initialised.")
    snapshot = metrics.snapshot()
    snapshot["circuit"] = metrics.inner.state
    return snapshot
