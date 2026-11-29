
import pytest

from app.schemas.legal_segment import LegalSegment

from app.models.ingestion import (
    IngestionDecision,
    RetrievalCollection,
)

from app.ai_engineering.legal_rag.normalization import (
    normalize_text,
    normalize_segment,
)


@pytest.fixture
def legal_segment():

    return LegalSegment(
        id="test:1",
        parent_id="test",
        kind="article",
        part=1,
        corpus="journal-officiel",
        lang="fr",
        text_lang="fr",
        year=2026,
        issue="001",
        source_path="journal-officiel/fr/2026/001.md",
        page_range=[12, 12],
        source_line_ranges=[
            {
                "page": 12,
                "start_line": 100,
                "end_line": 105,
            }
        ],
        article_label="Article 12",
        review_flags=[],
        text=(
            "Article 12.\n\n"
            "Le be\u0301ne\u0301ficiaire    "
            "ne peut pas exercer cette activité."
        ),
    )


def test_unicode_normalization():

    assert normalize_text("e\u0301") == "é"


def test_whitespace_normalization():

    text = "Article 12.\n\nLes    dispositions."

    assert normalize_text(text) == (
        "Article 12. Les dispositions."
    )


def test_normalize_segment(legal_segment):

    decision = IngestionDecision(
        collection=RetrievalCollection.LEGAL,
        reasons=("short_text",),
    )

    document = normalize_segment(
        legal_segment,
        decision,
    )

    assert document.collection == RetrievalCollection.LEGAL

    assert document.ingestion_reasons == ("short_text",)

    assert document.search_text == (
        "Article 12. Le bénéficiaire "
        "ne peut pas exercer cette activité."
    )


def test_original_text_preserved(legal_segment):

    original_text = legal_segment.text

    decision = IngestionDecision(
        collection=RetrievalCollection.LEGAL,
    )

    document = normalize_segment(
        legal_segment,
        decision,
    )

    assert document.segment.text == original_text

    assert document.segment.model_dump() == (
        legal_segment.model_dump()
    )

    assert "\n\n" in document.segment.text

    assert "\n\n" not in document.search_text


def test_source_metadata_preserved(legal_segment):

    decision = IngestionDecision(
        collection=RetrievalCollection.LEGAL,
    )

    document = normalize_segment(
        legal_segment,
        decision,
    )

    assert document.segment.id == legal_segment.id

    assert document.segment.page_range == [12, 12]

    assert document.segment.article_label == "Article 12"

    assert document.segment.source_path == (
        "journal-officiel/fr/2026/001.md"
    )


def test_review_segment_rejected(legal_segment):

    decision = IngestionDecision(
        collection=RetrievalCollection.REVIEW,
        reasons=("suspected_sommaire_entry",),
    )

    with pytest.raises(
        ValueError,
        match="Segment requires review",
    ):

        normalize_segment(
            legal_segment,
            decision,
        )
