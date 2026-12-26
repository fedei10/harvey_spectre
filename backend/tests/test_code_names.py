import json
from unittest.mock import AsyncMock

import pytest

from app.ai_engineering.agent.tools.legal_documents import create_lookup_legal_reference_tool
from app.ai_engineering.legal_rag.code_names import find_codes, own_article
from app.ai_engineering.legal_rag.lexical import analyze_query, build_lexical_query


@pytest.mark.parametrize("text, codes", [
    ("article 103 du code des sociétés commerciales", ("code des societes commerciales",)),
    ("art. 92 CSC", ("code des societes commerciales",)),
    ("article 5 du Code de commerce maritime", ("code de commerce maritime",)),
    ("article 410 du code de commerce", ("code de commerce",)),
    ("article 201 du code de procédure civile et commerciale", ("code de procedure civile",)),
    ("article 14 du code de travail", ("code du travail",)),
    ("article 2 de l’arrêté", ()),
    ("l'article premier de la Constitution tunisienne de 2022", ("constitution",)),
    ("Constitution", ("constitution",)),
    ("article 5 de la Constitution", ("constitution",)),
    ("article 5, la constitution d'une société", ()),
    ("article 5 constitution de société", ()),
])
def test_codes_are_recognised(text, codes):
    assert find_codes(text) == codes


def test_search_boosts_the_code_article_and_its_later_versions():
    query = json.dumps(build_lexical_query(analyze_query("article 92 du code des sociétés commerciales")))
    assert query.count("constant_score") == 2 and "article 92 nouveau" in query
    # Without an article number a code name changes nothing.
    assert "constant_score" not in json.dumps(build_lexical_query(analyze_query("le code du travail")))


def test_a_constitution_year_is_respected_and_longer_code_names_are_excluded():
    assert {"terms": {"publication_year": [2014]}} in own_article("constitution", ["1"], (2014,))["bool"]["filter"]
    assert "code de commerce maritime" in json.dumps(own_article("code de commerce", ["1"])["bool"]["must_not"])


@pytest.mark.anyio
async def test_lookup_by_code_name():
    client = AsyncMock()
    client.search.return_value = {"hits": {"hits": []}}
    tool = create_lookup_legal_reference_tool(client, "legal")
    await tool.ainvoke({"code_name": "Constitution de 2022", "article_number": "premier"})
    sent = json.dumps(client.search.await_args.kwargs["query"])
    assert '"1er"' in sent and "2022" in sent
    client.search.reset_mock()
    assert "Unknown code name" in await tool.ainvoke({"code_name": "code inconnu", "article_number": "1"})
    client.search.assert_not_awaited()
    await tool.ainvoke({"code_name": "loi inconnue", "law_number": "2004-63", "article_number": "5"})
    assert "2004-63" in json.dumps(client.search.await_args.kwargs["query"])
    with pytest.raises(Exception):
        await tool.ainvoke({"code_name": "code du travail"})
