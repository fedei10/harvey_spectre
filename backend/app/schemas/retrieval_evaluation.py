
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


QueryCategory = Literal[
    "exact_reference",
    "natural_language",
    "legal_concept",
    "procedural",
    "temporal",
    "cross_language",
]


class EvaluationQuestion(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )

    id: str

    query: str = Field(min_length=1)

    category: QueryCategory

    expected_evidence: str = Field(min_length=1)

    discovery_queries: list[str] = Field(
        default_factory=list
    )

    # Benchmark design (E04, E05, E07, E08). All optional so the original
    # six questions stay valid.
    language: Literal["fr", "ar"] = "fr"
    evidence_language: Literal["fr", "ar", "any"] = "any"
    split: Literal["dev", "test"] | None = None
    answerable: bool = True
    as_of: date | None = None
    source: Literal["manual", "known_item", "llm_draft", "feedback"] = "manual"


class RelevanceJudgment(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )

    query_id: str

    chunk_id: str

    relevance: int = Field(
        ge=0,
        le=2,
    )
