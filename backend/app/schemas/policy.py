"""Compatibility exports from app.ai_engineering.legal_rag.ingestion_policy."""
from app.ai_engineering.legal_rag.ingestion_policy import (
    ARABIC_PATTERN,
    IngestionDecision,
    RetrievalCollection,
    evaluate_segment,
    is_arabic_dominant,
)

__all__ = ["ARABIC_PATTERN", "IngestionDecision", "RetrievalCollection", "evaluate_segment", "is_arabic_dominant"]
