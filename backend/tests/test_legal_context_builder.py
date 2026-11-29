
import json

import pytest

from app.schemas.legal_search import LegalSearchHit
from app.schemas.legal_segment import SourceLineRange

from app.ai_engineering.legal_rag.context_builder import (
    build_legal_context,
)


def make_hit(
    chunk_id: str = "test-article-1",
    text: str = "Le contrat de travail est régi par la loi.",
) -> LegalSearchHit:

    return LegalSearchHit(
        chunk_id=chunk_id,
        parent_id="test-law-1",
        score=12.5,
        title="Loi de test",
        kind="article",
        document_type="loi",
        law_number="2026-1",
        article_number="1",
        original_text=text,
        publication_year=2026,
        jort_number="001",
        source_path="journal-officiel/fr/2026/001.md",
        page_range=[2, 2],
        source_line_ranges=[
            SourceLineRange(
                page=2,
                start_line=10,
                end_line=15,
            )
        ],
    )


def test_preserves_original_text():

    hit = make_hit()

    result = json.loads(
        build_legal_context([hit])
    )

    assert result["status"] == "ok"

    assert (
        result["evidence"][0]["text"]
        == hit.original_text
    )


def test_preserves_citation():

    hit = make_hit()

    result = json.loads(
        build_legal_context([hit])
    )

    evidence = result["evidence"][0]

    assert evidence["citation_id"] == hit.chunk_id
    assert evidence["source_path"] == hit.source_path
    assert evidence["page_range"] == [2, 2]

    assert (
        evidence["source_line_ranges"][0]["start_line"]
        == 10
    )


def test_removes_duplicate_chunks():

    hit = make_hit()

    result = json.loads(
        build_legal_context([hit, hit])
    )

    assert result["retrieved_count"] == 2
    assert len(result["evidence"]) == 1


def test_preserves_distinct_chunks_from_same_parent():

    first = make_hit("article-1")
    second = make_hit("article-2")

    result = json.loads(
        build_legal_context([first, second])
    )

    assert len(result["evidence"]) == 2


def test_empty_results():

    result = json.loads(
        build_legal_context([])
    )

    assert result["status"] == "no_matches"
    assert result["evidence"] == []


def test_context_budget():

    first = make_hit(
        chunk_id="article-1",
        text="Texte juridique. " * 100,
    )

    second = make_hit(
        chunk_id="article-2",
        text="Autre disposition. " * 100,
    )

    context = build_legal_context(
        [first, second],
        max_chars=3000,
    )

    result = json.loads(context)

    assert len(context) <= 3000
    assert len(result["evidence"]) == 1

    assert (
        result["evidence"][0]["text"]
        == first.original_text
    )


def test_no_evidence_fits_budget():

    hit = make_hit(
        text="Texte juridique. " * 100,
    )

    result = json.loads(
        build_legal_context(
            [hit],
            max_chars=200,
        )
    )

    assert (
        result["status"]
        == "no_evidence_within_budget"
    )

    assert result["evidence"] == []


def test_invalid_budget():

    with pytest.raises(ValueError):

        build_legal_context(
            [],
            max_chars=0,
        )
