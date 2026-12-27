
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.legal_segment import SourceLineRange


class LegalSearchHit(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )

    chunk_id: str
    parent_id: str

    score: float

    title: str | None = None
    kind: str

    document_type: str | None = None
    law_number: str | None = None
    article_number: str | None = None

    provision_links: list[dict[str, str]] = Field(default_factory=list, exclude=True)

    # Arabic passages only: the French passage they translate.
    fr_chunk_id: str | None = Field(default=None, exclude=True)

    original_text: str

    publication_year: int
    jort_number: str

    source_path: str
    page_range: list[int]
    source_line_ranges: list[SourceLineRange]
