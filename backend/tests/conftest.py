import pytest

from app.core.config import settings


@pytest.fixture(autouse=True)
def no_groq_chat(monkeypatch):
    """Tests must never reach the real Groq API with the developer's key."""
    monkeypatch.setattr(settings, "GROQ_CHAT_MODEL", "")
