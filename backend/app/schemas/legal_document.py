from pydantic import BaseModel, ConfigDict, Field

from app.schemas.legal_segment import LegalSegment
from app.models.ingestion import RetrievalCollection


class NormalizedLegalDocument(BaseModel):

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )

    segment: LegalSegment

    collection: RetrievalCollection

    ingestion_reasons: tuple[str, ...] = ()

    search_text: str = Field(min_length=1)