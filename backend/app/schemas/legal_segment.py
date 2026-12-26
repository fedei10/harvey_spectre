
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


# --------------------------------------------------
# 1. Supported corpus names
# --------------------------------------------------

CorpusType = Literal[
    "journal-officiel",
    "annonces-legales",
    "tribunal-immobilier",
    "web-official",
]


# --------------------------------------------------
# 2. Supported segment kinds
# --------------------------------------------------

SegmentKind = Literal[
    "announcement",
    "act",
    "act_context",
    "act_signature",
    "article",
    "registration_claim",
    "tribunal_notice",
]


# --------------------------------------------------
# 3. Source line range
# --------------------------------------------------

class SourceLineRange(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="allow",
    )

    page: int = Field(ge=0)

    start_line: int = Field(ge=0)

    end_line: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_line_order(self):

        if self.end_line < self.start_line:
            raise ValueError(
                "end_line cannot be smaller than start_line"
            )

        return self


# --------------------------------------------------
# 4. Main legal segment
# --------------------------------------------------

class LegalSegment(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="allow",
    )

    # Identity
    id: str
    parent_id: str
    part: int

    # Classification
    corpus: CorpusType
    kind: SegmentKind
    lang: str
    text_lang: str

    # Publication
    year: int
    issue: str

    # Provenance
    source_path: str
    page_range: list[int]
    source_line_ranges: list[SourceLineRange]

    # Quality
    review_flags: list[str] = Field(
        default_factory=list
    )

    # Legal metadata
    title: str | None = None
    issuer: str | None = None
    instrument_type: str | None = None
    instrument_number: str | None = None
    article_label: str | None = None
    enacting_formula: str | None = None

    # Announcement / tribunal metadata
    section: str | None = None
    tracking_id: str | None = None
    claim_number: str | None = None
    governorate: str | None = None

    # Content
    text: str = Field(
        min_length=1,
        max_length=6000,
    )

    @field_validator(
        "id",
        "parent_id",
        "source_path",
        "issue",
        "text",
    )
    @classmethod
    def validate_non_empty(cls, value: str):

        if not value.strip():
            raise ValueError("Value cannot be empty")

        return value
