
import json

import pytest

from app.schemas.legal_segment import LegalSegment

from app.ai_engineering.legal_rag.ingestion_policy import (
    evaluate_segment,
)

from app.ai_engineering.legal_rag.normalization import (
    normalize_segment,
)

from app.infrastructure.elasticsearch.serializer import (
    compute_content_hash,
    serialize_document,
)

from app.infrastructure.elasticsearch.index import (
    INDEX_MAPPINGS,
)


@pytest.fixture
def document():

    segment = LegalSegment(
        id="journal-officiel/fr/2026/001:test:1",
        parent_id="journal-officiel/fr/2026/001:test",
        kind="article",
        part=1,
        corpus="journal-officiel",
        lang="fr",
        text_lang="fr",
        year=2026,
        issue="001",
        source_path="journal-officiel/fr/2026/001.md",
        page_range=[12, 13],
        source_line_ranges=[
            {
                "page": 12,
                "start_line": 100,
                "end_line": 105,
            }
        ],
        article_label="Article 12",
        title="Dispositions générales",
        text="Article 12.\n\nLe bénéficiaire ne peut pas.",
        review_flags=[],
        custom_metadata="preserved",
    )

    decision = evaluate_segment(segment)

    return normalize_segment(segment, decision)


def test_document_identity(document):

    record = serialize_document(document)

    assert record["chunk_id"] == document.segment.id

    assert record["parent_id"] == document.segment.parent_id


def test_content_preserved(document):

    record = serialize_document(document)

    assert record["original_text"] == document.segment.text

    assert record["content"] == document.search_text

    assert "\n\n" in record["original_text"]

    assert "\n\n" not in record["content"]


def test_metadata_preserved(document):

    record = serialize_document(document)

    assert record["collection"] == "legal"
    assert record["publication_year"] == 2026
    assert record["jort_number"] == "001"
    assert record["page_number"] == 12
    assert record["page_range"] == [12, 13]
    assert record["article_number"] == "Article 12"

    assert record["source_metadata"] == {
        "custom_metadata": "preserved"
    }


def test_optional_fields(document):

    record = serialize_document(document)

    assert "law_number" not in record
    assert "publication_date" not in record
    assert "source_url" not in record


def test_content_hash():

    first = compute_content_hash("Article premier.")
    second = compute_content_hash("Article premier.")
    third = compute_content_hash("Article deuxième.")

    assert first == second
    assert first != third
    assert len(first) == 64


def test_mapping_compatibility(document):

    record = serialize_document(document)

    mapped_fields = set(
        INDEX_MAPPINGS["properties"]
    )

    unknown_fields = set(record) - mapped_fields

    assert not unknown_fields, (
        f"Unmapped fields: {unknown_fields}"
    )


def test_json_serializable(document):

    record = serialize_document(document)

    encoded = json.dumps(
        record,
        ensure_ascii=False,
    )

    assert json.loads(encoded) == record
