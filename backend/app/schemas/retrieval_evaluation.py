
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
