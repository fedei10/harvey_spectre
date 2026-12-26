import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.ai_engineering.legal_rag.evaluation.agent_eval import parse_run, summarize

GOOD = "journal-officiel/fr/1973/007:L141:article:L338:1"


def call(id_, name, **args):
    return {"id": id_, "name": name, "args": args, "type": "tool_call"}


def test_parse_run_reads_trajectory_evidence_and_citations():
    evidence = {"status": "ok", "evidence": [{
        "citation_id": GOOD, "title": "Décret n° 73-53", "document_type": "decret",
        "law_number": "73-53", "article_number": "32", "text": "ART. 32. — un an.",
    }]}
    messages = [
        HumanMessage("Que prévoit l'article 32 ?"),
        AIMessage("", tool_calls=[call("a", "search_legal_documents", query="article 32"),
                                  call("b", "web_search", query="x")]),
        ToolMessage(json.dumps(evidence), tool_call_id="a"),
        ToolMessage(json.dumps({"status": "error", "results": []}), tool_call_id="b"),
        AIMessage("", tool_calls=[call("c", "search_legal_documents", query="article 32")]),
        ToolMessage(json.dumps({"status": "no_matches", "evidence": []}), tool_call_id="c"),
        AIMessage(f"Un an [{GOOD}], voir aussi journal-officiel/fr/2001/001:L1:article:L2:9."),
    ]
    run = parse_run("Que prévoit l'article 32 ?", messages)

    assert run.retrieved_ids == [GOOD]
    assert run.contexts == ["Décret n° 73-53\ndecret n° 73-53, article 32\nART. 32. — un an."]
    checks = run.checks([GOOD])
    assert checks["tools"] == ["search_legal_documents", "web_search", "search_legal_documents"]
    assert checks["repeated_calls"] == 1
    assert checks["failed_calls"] == 1
    assert checks["evidence_retrieved"] and checks["evidence_cited"]
    assert checks["invented_citations"] == ["journal-officiel/fr/2001/001:L1:article:L2:9"]
    assert not checks["web_without_corpus"]

    summary = summarize([{"checks": checks, "scores": {"faithfulness": 0.5}}, {"error": "boom", "scores": {}}])
    assert summary["cases"] == 2 and summary["errors"] == 1
    assert summary["faithfulness"] == 0.5 and summary["cases_with_invented_citations"] == 1


def test_cited_ids_accept_typographic_hyphens():
    messages = [AIMessage("", tool_calls=[call("a", "search_legal_documents", query="x")]),
                ToolMessage(json.dumps({"status": "ok", "evidence": [{"citation_id": GOOD, "text": "t"}]}), tool_call_id="a"),
                AIMessage("Un an【" + GOOD.replace("-", "\u2011") + "】")]
    checks = parse_run("q", messages).checks([GOOD])
    assert checks["evidence_cited"] and checks["invented_citations"] == []
