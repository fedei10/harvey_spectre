from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ConfigDict


MAX_DOCUMENT_CHARS = 30_000


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    message: str = Field(min_length=1)
    conversation_id: str | None = None
    model: str | None = None
    # Replace the latest turn instead of adding a new one.
    regenerate: bool = False
    mode: Literal["research"] | None = None
    # Text returned by POST /v1/documents.
    document: str | None = Field(default=None, max_length=MAX_DOCUMENT_CHARS)


class DocumentText(BaseModel):
    text: str
    truncated: bool


class ChatResponse(BaseModel):
    response: str
    conversation_id: str


class ConversationResponse(BaseModel):
    conversation_id: str
    messages: list[dict[str, Any]]


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str
    updated_at: datetime


class RenameRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    conversation_id: str = Field(min_length=1, max_length=200)
    message_id: str = Field(min_length=1, max_length=200)
    rating: Literal[-1, 1]
    comment: str | None = Field(default=None, max_length=2000)
    question: str | None = Field(default=None, max_length=8000)
    answer: str | None = Field(default=None, max_length=40000)
