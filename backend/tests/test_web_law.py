"""Only the right, complete, French law gets through; gaps come from what users asked."""
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.ai_engineering.agent.nodes.llm import merge_evidence
from app.ai_engineering.legal_rag import improvement as imp
from app.ai_engineering.legal_rag.ingestion_policy import evaluate_segment
from app.ai_engineering.legal_rag.web_law import check_law, extract_law, law_segments, split_articles, unprinted_articles
from app.models.ingestion import RetrievalCollection
from app.services.chat import unseen_citations

LAW = """Loi n° 2018-20 du 17 avril 2018, relative aux Startups (1).
Au nom du peuple,
L'Assemblée des représentants du peuple ayant adopté,
Vu la loi n° 2016-71 du 30 septembre 2016,
Article premier - La présente loi a pour objectif de mettre en place un cadre incitatif.
Art. 2 - On entend par startup, au sens de
l'article 5. de la loi n° 2016-71, toute société commerciale.
Art. 3 - Est créé un label startup accordé aux sociétés qui remplissent les conditions."""


def test_right_law_is_split_and_searchable_by_number():
    assert check_law(LAW, "2018-20") == []
    segments = law_segments(LAW, "2018-20", "https://www.mtc.gov.tn/l.pdf", "2026-12-23")
    assert [s.article_label for s in segments] == ["premier", "2", "3"]
    assert "l'article 5." in segments[1].text
    assert segments[0].title == "Loi n° 2018-20 du 17 avril 2018, relative aux Startups"
    assert {(s.corpus, s.instrument_number, s.instrument_type) for s in segments} == {("web-official", "2018-20", "loi")}
    assert evaluate_segment(segments[0]).collection == RetrievalCollection.LEGAL


def test_wrong_arabic_or_broken_text_is_refused():
    assert check_law(LAW, "2016-71")                                    # cited, not published
    assert check_law("قانون عدد 20 لسنة 2018 مؤرخ في 17 أفريل 2018", "2018-20")
    assert check_law("Présentation de la loi n° 2018-20 du 17 avril 2018", "2018-20")  # no articles
    lost = LAW.replace("Art. 2 -", "")
    assert check_law(lost, "2018-20") == [] and unprinted_articles(lost) == [2]        # a warning
    assert check_law(lost + "\nArt. 5 - Fin.", "2018-20")                              # two lost: refused
    with pytest.raises(ValueError):
        law_segments(LAW, "2016-71", "https://x.gov.tn", "")
    assert len(split_articles(LAW)) == 3


def tool(name, evidence):
    return ToolMessage(name=name, content=json.dumps({"evidence": evidence}), tool_call_id="t")


def test_turn_signals_name_the_missing_law_but_ignore_guesses():
    cites_it = tool("search_legal_documents", [{"citation_id": "a", "law_number": "2018-840", "document_type": "decret"}])
    assert imp.turn_signals("avantages de la loi n° 2018-20 ?", [cites_it]) == [("missing_law", "2018-20")]
    found = tool("lookup_legal_reference", [{"citation_id": "b", "law_number": "92-52", "document_type": "loi"}])
    assert imp.turn_signals("article 4 de la loi n° 92-52", [found]) == []
    assert imp.turn_signals("fumer dans un café", [tool("search_legal_documents", [])]) == [("abstained", "")]
    assert imp.turn_signals("bonjour", []) == []


def test_final_evidence_is_deduplicated_and_bounded():
    a = {"citation_id": "a", "rank": 2, "text": "x" * 50}
    text = merge_evidence([tool("s", [a]), tool("s", [{**a, "rank": 1}, {"citation_id": "b", "rank": 2, "text": "y" * 500}])], 300)
    assert text.count('"a"') == 1 and '"b"' not in text


def test_one_law_is_cut_out_of_a_gazette_file():
    law = LAW.replace("Art. 2 -", "Art. \n2-")
    gazette = ("Art. 53 - Fin d'une autre loi.\nTunis, le 17 avril 2018.\nN° 32 \nPage 1200 \n" + law
               + "\nTunis, le 17 avril 2018.\nLoi n° 2018-21 du 17 avril 2018, portant approbation.\nAu nom du peuple,\nArticle premier - Autre.")
    text = extract_law(gazette, "2018-20")
    assert check_law(text, "2018-20") == []
    assert [a[0] for a in split_articles(text)] == ["1", "2", "3"]
    assert "Autre" not in text and "Page 1200" not in text


def test_citations_that_no_tool_returned_are_reported():
    seen, other = "journal-officiel/fr/1992/033:L252:article:L286:1", "web-official/fr/2018-52-ab12:L1:article:L9:1"
    evidence = tool("lookup_legal_reference", [{"citation_id": seen}])
    assert unseen_citations([HumanMessage("q"), evidence, AIMessage(f"`{seen}`, ({other}).")]) == [other]
    assert unseen_citations([HumanMessage("q"), evidence, AIMessage(f"Source : {seen}")]) == []
    typographic = seen.replace("-", "\u2011")
    assert typographic != seen
    assert unseen_citations([HumanMessage("q"), evidence, AIMessage(f"Source : {typographic}")]) == []
