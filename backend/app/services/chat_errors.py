"""Safe, shared error messages for JSON and streaming chat."""
import openai
from langgraph.errors import GraphRecursionError
from groq import AuthenticationError, APITimeoutError, GroqError, RateLimitError

from app.core.exceptions import ModelProvidersUnavailable


def chat_error(exc: Exception) -> tuple[int, str]:
    if isinstance(exc, ModelProvidersUnavailable):
        return 503, "The model providers are temporarily unavailable. Please retry."
    if isinstance(exc, GraphRecursionError):
        return 503, "Research could not finish. Try a narrower question."
    if isinstance(exc, (TimeoutError, openai.APITimeoutError)):
        return 504, "The model took too long to respond. Please retry."
    if isinstance(exc, openai.RateLimitError):
        return 503, "The model is temporarily rate limited. Please retry later."
    if isinstance(exc, APITimeoutError):
        return 504, "Groq request timed out."
    if isinstance(exc, AuthenticationError):
        return 503, "Groq rejected the configured API key."
    if isinstance(exc, RateLimitError):
        return 503, "Groq rate limit or quota exceeded."
    if isinstance(exc, GroqError):
        return 502, "Groq chat request failed."
    if isinstance(exc, ValueError):
        return 503, "Chat configuration or response is invalid."
    return 500, "Chat failed. Please try again."
