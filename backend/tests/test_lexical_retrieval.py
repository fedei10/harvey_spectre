"""Phase III lexical retrieval: query analysis, query building, diversity."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.ai_engineering.legal_rag.lexical import (
    LexicalConfig, analyze_query, article_variants, build_lexical_query, diversify, law_number_variants,
)
from app.ai_engineering.legal_rag.retrieval import LexicalLegalRetriever


def test_analysis_extracts_references_and_expansions():
    analysis = analyze_query("Quel est le contenu de l’article premier du décret n° 64-418 ?")
    assert analysis.text == "contenu de l'article premier du décret n° 64-418"
    assert (analysis.law_numbers, analysis.articles, analysis.instrument_types) == (("1964-418",), ("1",), ("decret",))
    sarl = analyze_query("Comment constituer une SARL « capital minimum » en 2019 ?")
    assert sarl.expansions == ("société à responsabilité limitée",)
    assert sarl.phrases == ("capital minimum",) and sarl.years == (2019,)


def test_stored_spellings_are_covered():
    assert {"57-1", "1957-1"} <= set(law_number_variants("1957-1"))
    assert "16-71" not in law_number_variants("2016-71")
    assert {"premier", "1er"} <= set(article_variants("1"))


def dumped(query) -> str:
    return json.dumps(query, ensure_ascii=False)


def test_every_feature_can_be_switched_off():
    question = "Article premier de la loi n° 99-71 sur le licenciement « motif réel » en 1999"
    full = dumped(build_lexical_query(analyze_query(question)))
    for marker in ('"law_number"', '"article_number"', '"phrase"', '"fuzziness"', "rupture du contrat", '"boosting"', '"minimum_should_match": "2<60%"'):
        assert marker in full
    bare_config = LexicalConfig.ablations()["bare"]
    bare = dumped(build_lexical_query(analyze_query(question, bare_config), bare_config))
    for marker in ('"law_number"', '"phrase"', '"fuzziness"', "rupture du contrat", '"boosting"', "minimum_should_match"):
        assert marker not in bare
    assert '"collection": "legal"' in bare


def test_reference_queries_do_not_depend_on_wording():
    query = build_lexical_query(analyze_query("loi n° 99-71"))
    must = query["boosting"]["positive"]["bool"]["must"][0]["bool"]
    assert must["minimum_should_match"] == 1
    assert any("law_number" in clause.get("terms", {}) for clause in must["should"])


def test_diversify_caps_chunks_per_act_in_rank_order():
    hits = [SimpleNamespace(parent_id=p, chunk_id=f"{p}{i}") for i, p in enumerate("AAABAC")]
    assert [h.chunk_id for h in diversify(hits, 4, 2)] == ["A0", "A1", "B3", "C5"]
    assert len(diversify(hits, 3, None)) == 3
    assert [h.chunk_id for h in diversify(hits[:3], 3, 2)] == ["A0", "A1", "A2"]  # backfill


@pytest.mark.asyncio
async def test_retriever_over_fetches_then_diversifies():
    source = dict(parent_id="A", title=None, kind="article", original_text="t", publication_year=1999,
                  jort_number="61", source_path="x", page_range=[1], source_line_ranges=[])
    client = AsyncMock()
    client.search.return_value = {"hits": {"hits": [
        {"_source": {**source, "chunk_id": f"c{i}", "parent_id": "A" if i < 3 else "B"}, "_score": 10 - i}
        for i in range(6)
    ]}}
    hits = await LexicalLegalRetriever(client, "idx").search("loi n° 99-71", top_k=3)
    assert [h.chunk_id for h in hits] == ["c0", "c1", "c3"]
    assert client.search.await_args.kwargs["size"] == 9
    with pytest.raises(ValueError):
        await LexicalLegalRetriever(client, "idx").search("  ")


def test_normalization_survives_courtesy_and_keyword_typos():
    from app.ai_engineering.legal_rag.lexical import normalize_query_text
    assert normalize_query_text("Bonjour, pourriez-vous m'aider ? Que prévoit l'artcile 32 du décert n° 73-53 ? Merci d'avance.") \
        == "Que prévoit l'article 32 du décret n° 73-53"
    assert analyze_query("artilce 5 de la loi n° 99-71").articles == ("5",)
    assert normalize_query_text("Organisation provisoire") == "Organisation provisoire"  # no false repairs


def test_a_title_taken_from_a_heading_is_not_ranked_as_a_defect():
    negative = build_lexical_query(analyze_query("code du travail"))["function_score"]["query"]["boosting"]["negative"]["bool"]
    assert negative["filter"] == [{"exists": {"field": "review_flags"}}]
    assert negative["must_not"] == [{"term": {"review_flags": "title_from_heading"}}]


def test_everyday_question_gets_statutory_words_and_prefers_statutes():
    analysis = analyze_query("Quelle peine pour consommation de cannabis ?")
    assert "stupéfiants" in analysis.text and "function_score" in build_lexical_query(analysis)


def test_question_naming_a_text_is_left_alone():
    for question in ("loi n° 92-52 cannabis", "arrêté sur le cannabis", "article 5 de la loi n° 92-52 cannabis"):
        analysis = analyze_query(question)
        assert "stupéfiants" not in analysis.text, question
        assert "function_score" not in build_lexical_query(analysis), question
