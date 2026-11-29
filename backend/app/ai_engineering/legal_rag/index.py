"""Compatibility exports from app.infrastructure.elasticsearch.index."""
from app.infrastructure.elasticsearch.index import (
    INDEX_MAPPINGS,
    INDEX_SETTINGS,
    create_legal_index,
)

__all__ = ["INDEX_MAPPINGS", "INDEX_SETTINGS", "create_legal_index"]
