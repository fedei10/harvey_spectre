from pydantic import BaseModel
from enum import Enum
from dataclasses import dataclass


class RetrievalCollection(str, Enum):
    LEGAL = "legal"
    CONTEXT = "context"
    BUSINESS = "business"
    REVIEW = "review"


@dataclass(frozen=True)
class IngestionDecision:
    collection: RetrievalCollection
    reasons: tuple[str, ...] = ()
