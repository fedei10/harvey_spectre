from datetime import date

from app.ai_engineering.legal_rag.code_status import article_status
from app.ai_engineering.legal_rag.corpus.references import canonical_article, find_articles
from app.ai_engineering.legal_rag.legal_graph import LegalGraph, Relation, effective_date
from app.ai_engineering.legal_rag.lexical import analyze_query


def test_compound_reference():
    for label in ("6-4", "6 - 4", "6‑4", "6–4"):
        assert canonical_article(label) == "6-4"
        assert analyze_query(f"Article {label} du code du travail").articles == ("6-4",)
    assert find_articles("Article 2 - 2025")[0].label == "2"


def test_unknown_is_not_in_force():
    assert article_status("commerce", ["177"], [])["177"].status == "unknown"
    assert LegalGraph().status("loi:missing")["in_force"] is None


def test_missing_effective_date_stays_unknown():
    assert effective_date("entre en vigueur trois mois après sa publication.", date(2022, 1, 1)) is None
    graph = LegalGraph(relations=[Relation("x", "y", "replaces_article", "6-4", "text")])
    assert graph.article_as_of("y", "6-4", date(2010, 1, 1)) is None


def test_compound_ranges_and_same_code_additions():
    from app.ai_engineering.legal_rag.code_status import expand, read_changes
    from test_legal_graph import seg, LAW, LAW_TITLE
    assert expand("6-2 à 6-4, 21-12 à 21-13") == ["6-2", "6-3", "6-4", "21-12", "21-13"]
    line = ("Article premier. - Sont modifiées les dispositions des articles 6, 21 du code du travail "
            "promulgué par la loi n°66-27 du 30 avril 1966 et sont ajoutés à ce code les articles "
            "6-2 à 6-4, 21-2 à 21-13 et ce comme suit :")
    changes = read_changes(seg(LAW, "article", line, 1999, LAW_TITLE, instrument_type="loi"))
    assert {(c.code, c.article, c.kind) for c in changes} >= {
        ("travail", "6-4", "added"), ("travail", "21-12", "added")
    }


def test_no_publication_or_signature_fallback():
    assert effective_date("Aucune date ici", date(2016, 5, 3)) is None
    assert effective_date("entre en vigueur à compter de sa signature.", date(2016, 5, 3)) is None
    assert effective_date("entre en vigueur à compter de sa publication.", date(2016, 5, 3)) == date(2016, 5, 3)


def test_build_and_validate_links_and_reviews(tmp_path):
    from app.ai_engineering.legal_rag.provisions import build_links
    from app.ai_engineering.legal_rag.code_status import Change
    import pytest
    changes = [Change("travail", "6-4", "replaced", "Loi", date(2025, 5, 21), "lead", "changes")]
    act = [
        dict(id="lead", text="changes", article_label="premier", parent_id="a", part=1),
        dict(id="other", text="Article 6 - 2 (nouveau)", article_label="6-2", parent_id="a", part=1),
        dict(id="body", text="Article 6 - 4 (nouveau)", article_label="6-4", parent_id="a", part=1)]
    links, sheet = build_links(changes, [act], {})
    assert set(links) == {"lead", "body"}
    assert links["body"][0]["ref"] == "travail:6-4"
    assert links["body"][0]["role"] == "body"
    assert "effective_from" not in links["lead"][0]
    row = dict(sheet[0], decision="approved", reviewer="test", effective_from="2025-06-01",
               effective_until="2026-03-01")
    links, _ = build_links(changes, [act], {row["review_id"]: row})
    assert links["lead"][0]["effective_until"] == "2026-03-01"
    act[2]["text"] += " corrected"
    with pytest.raises(ValueError):
        build_links(changes, [act], {row["review_id"]: row})


def test_provision_ranking_and_unknowns():
    from app.ai_engineering.legal_rag.provisions import order_history, history_notes
    from types import SimpleNamespace
    def candidate(key, role, year, **dates):
        link = dict(ref="travail:6-4", role=role, kind="replaced", evidence=key, **dates)
        return SimpleNamespace(chunk_id=key, publication_year=year, provision_links=[link])
    old = candidate("a", "body", 1996, effective_from="1996-01-01", effective_until="2025-06-01")
    new = candidate("b", "body", 2025, effective_from="2025-06-01", effective_until="2026-02-01")
    pending = candidate("c", "instruction", 2026)
    keys = {"travail:6-4"}
    assert order_history([new, old], keys, date(2010, 1, 1))[0] is old
    assert order_history([old, new], keys, date(2025, 6, 1))[0] is new
    assert "unverified" in history_notes([pending], keys, date(2026, 1, 1))
    assert "unresolved" in history_notes([new], keys, date(2026, 2, 1))


async def _invoke_code_tool():
    from app.ai_engineering.agent.tools.legal_documents import create_lookup_legal_reference_tool
    from langchain_core.messages import AIMessage, HumanMessage
    from langgraph.prebuilt import ToolNode
    from test_agent_tools import source, es_response
    from unittest.mock import AsyncMock
    import json
    client = AsyncMock()
    tool = create_lookup_legal_reference_tool(client, "legal")
    link = {"ref": "travail:6-4", "kind": "replaced", "role": "instruction", "evidence": "lead"}
    client.search.return_value = es_response(
        source("lead", provision_links=[link]), source("text", provision_links=[dict(link, role="body")]))
    from langgraph.graph import StateGraph, MessagesState, START
    node = StateGraph(MessagesState).add_node("tools", ToolNode([tool])).add_edge(START, "tools").compile()
    async def ask(question, args):
        call = AIMessage(content="", tool_calls=[dict(name=tool.name, id="x", args=args)])
        output = await node.ainvoke({"messages": [HumanMessage(content=question), call]})
        return output["messages"][-1]
    msg = await ask("Article 6-4 du code du travail", {"code_name": "code du travail", "article_number": "6-4"})
    assert "travail:6-4" in json.dumps(client.search.await_args.kwargs["query"])
    assert "unverified" in msg.artifact
    assert "runtime" not in tool.tool_call_schema.model_json_schema()["properties"]
    assert [x["citation_id"] for x in json.loads(msg.content)["evidence"]] == ["text", "lead"]
    client.search.return_value = es_response(source("dec", document_type="decret"), source("law", document_type="loi"))
    msg = await ask("Quel est le contenu de l'article premier de la loi n° 99-71 ?",
                    {"law_number": "99-71", "article_number": "1"})
    assert json.loads(msg.content)["evidence"][0]["citation_id"] == "law"
    assert "premier" in json.dumps(client.search.await_args.kwargs["query"])


def test_real_tool_runtime():
    import asyncio
    asyncio.run(_invoke_code_tool())


def test_original_body_and_roles_cannot_be_mistaken_for_an_instruction():
    from app.ai_engineering.legal_rag.provisions import link_originals
    links = {"a": [dict(ref="commerce:177", role="instruction", kind="repealed", evidence="a")]}
    link_originals(links, {"commerce": {"177": ["b"], "178": ["c"]}})
    assert set(links) == {"a", "b"}
    assert links["b"] == [dict(ref="commerce:177", role="original", kind="historical", evidence="b")]


def test_rejects_bad_review_rows_and_preserves_source(tmp_path):
    import json
    import pytest
    from app.repositories.provision_links import read_reviews, link_corpus
    source, output = tmp_path / "clean.jsonl", tmp_path / "linked.jsonl"
    record = {"id": "x", "text": "Un texte original."}
    source.write_text(json.dumps(record) + "\n")
    link_corpus(source, output, {"x": [{"ref": "travail:6-4"}]})
    assert json.loads(source.read_text()) == record
    assert json.loads(output.read_text())["text"] == record["text"]
    with pytest.raises(FileExistsError):
        link_corpus(source, output, {})
    sheet = tmp_path / "test.csv"
    sheet.write_text("review_id;decision\nkey;approved\nkey;rejected\n")
    with pytest.raises(ValueError):
        read_reviews(sheet)
