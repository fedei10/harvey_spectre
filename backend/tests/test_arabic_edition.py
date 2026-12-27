"""Arabic edition of the laws: pairing with the French text, search and fallbacks."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import numpy as np
import pytest
from langchain_core.messages import HumanMessage

from app.ai_engineering.agent.tools.legal_documents import create_read_legal_document_tool
from app.ai_engineering.agent.tools.legal_search import create_legal_search_tool
from app.ai_engineering.legal_rag.retrieval import ArabicEditionRetriever, ArabicGapDense
from app.schemas.legal_search import LegalSearchHit
from scripts.build_arabic_index import arabic_laws, missing_in_french, pair, split_inner_articles

FR, AR = "journal-officiel/fr/2017/065:L89:article:L107:1", "journal-officiel/ar/2017/065:L80:article:L99:1"


def hit(chunk: str, score: float = 1.0, **fields) -> LegalSearchHit:
    return LegalSearchHit(**{
        "chunk_id": chunk, "parent_id": chunk.split(":")[0], "score": score, "kind": "article", "original_text": chunk,
        "publication_year": 2017, "jort_number": "065", "source_path": chunk.split(":")[0] + ".md",
        "page_range": [1], "source_line_ranges": [], **fields})


def client_with(*hits):
    client = AsyncMock()
    client.search.return_value = {"hits": {"hits": [
        {"_id": h.chunk_id, "_score": 1.0, "_source": h.model_dump(exclude={"score"}) | {"fr_chunk_id": h.fr_chunk_id}}
        for h in hits]}}
    return client


class Fixed:
    def __init__(self, *hits, error=None):
        self.hits, self.error, self.calls = list(hits), error, 0

    async def search(self, query, top_k=5, filters=None):
        self.calls += 1
        if self.error:
            raise self.error
        return self.hits[:top_k]


def edition(base, arabic=None, *twins):
    return ArabicEditionRetriever(base, ArabicGapDense(Fixed(hit("f", 0.5)), arabic or Fixed()), client_with(*twins), "ar")


@pytest.mark.asyncio
async def test_results_keep_their_order_and_links_in_arabic():
    links = [{"ref": "travail:14", "role": "original"}]
    base = Fixed(hit("journal-officiel/fr/1966/020:L1:article:L2:1", 3.0), hit(FR, 2.0, provision_links=links))
    old, new = await edition(base, None, hit(AR, fr_chunk_id=FR)).search("violence")
    assert old.chunk_id.startswith("journal-officiel/fr/1966")  # no Arabic edition: stays French
    assert (new.chunk_id, new.score, new.provision_links) == (AR, 2.0, links)


@pytest.mark.asyncio
async def test_missing_laws_join_by_score_and_failures_keep_french():
    french, gap = Fixed(hit(FR, 0.6), hit("b", 0.4)), Fixed(hit(AR, 0.5))
    assert [h.chunk_id for h in await ArabicGapDense(french, gap).search("q", top_k=2)] == [FR, AR]
    assert len(await ArabicGapDense(french, Fixed(error=ConnectionError())).search("q")) == 2
    with pytest.raises(ConnectionError):
        await ArabicGapDense(Fixed(error=ConnectionError()), gap).search("q")
    broken = edition(french)
    broken.client.search.side_effect = ConnectionError
    assert [h.chunk_id for h in await broken.search("q")] == [FR, "b"]


@pytest.mark.asyncio
async def test_a_law_number_absent_from_french_is_read_in_arabic():
    base, arabic = Fixed(hit("b", law_number="1999-71")), Fixed(hit(AR, law_number="2018-20"))
    assert (await edition(base, arabic).search("loi n° 2018-20"))[0].chunk_id == AR
    await edition(base, arabic).search("loi n° 1999-71")
    assert arabic.calls == 1


@pytest.mark.asyncio
async def test_the_question_adds_only_an_arabic_law_that_ranks_high():
    base = Fixed(hit("a"), hit("b"))
    found = await edition(base, Fixed(hit(AR, 0.9))).search("label startup", 2, "علامة مؤسسة ناشئة")
    assert [h.chunk_id for h in found] == [AR, "a"] and len(base.hits) == 2
    low = edition(base, Fixed(hit(AR, 0.1)))
    low.question_depth = 1
    assert [h.chunk_id for h in await low.search("label startup", 2, "علامة")] == ["a", "b"]


@pytest.mark.asyncio
async def test_article_numbers_without_a_law_leave_an_arabic_query():
    base = Fixed()
    base.search = AsyncMock(return_value=[])
    await edition(base).search("عقوبات العنف الفصول 14 15 و16 الزوجي")
    assert base.search.await_args.args[0].split() == ["عقوبات", "العنف", "الزوجي"]


@pytest.mark.asyncio
@pytest.mark.parametrize("question,expected", [("ماذا ينص القانون على العنف؟", AR), ("Que dit la loi ?", FR)])
async def test_the_question_language_chooses_the_edition(question, expected):
    tool = create_legal_search_tool(Fixed(hit(FR)), arabic=edition(Fixed(hit(FR)), None, hit(AR, fr_chunk_id=FR)))
    runtime = SimpleNamespace(state={"messages": [HumanMessage(question)]})
    content, _ = await tool.coroutine(query="violence", top_k=1, runtime=runtime)
    assert json.loads(content)["evidence"][0]["citation_id"] == expected


@pytest.mark.asyncio
async def test_an_arabic_citation_is_read_from_its_own_index():
    client = client_with(hit(AR))
    tool = create_read_legal_document_tool(client, "legal", edition(Fixed()))
    await tool.ainvoke({"citation_id": AR})
    assert {c.kwargs["index"] for c in client.search.await_args_list} == {"ar"}


def test_builder_drops_contents_copies_and_pairs_same_article_only(tmp_path):
    base = {"corpus": "journal-officiel", "lang": "ar", "text_lang": "ar", "instrument_type": "قانون", "part": 1,
            "instrument_number": "2018-20", "review_flags": [], "title": "قانون عدد 20 لسنة 2018 (1).", "year": 2018,
            "issue": "032", "source_path": "journal-officiel/ar/2018/032.md", "page_range": [1], "source_line_ranges": []}
    rows = [base | {"id": "toc", "parent_id": "t", "kind": "act", "text": "نص " * 50},
            base | {"id": "a1", "parent_id": "p", "kind": "article", "article_label": "الأول", "text": "نص " * 50},
            base | {"id": "a2", "parent_id": "p", "kind": "article", "article_label": "2", "text": "نص " * 50}]
    path = tmp_path / "s.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    records = arabic_laws(path)
    assert [(r["chunk_id"], r["article_number"], r["document_type"]) for r in records] == [("a1", "1", "loi"), ("a2", "2", "loi")]
    assert records[0]["title"] == "قانون عدد 20 لسنة 2018"
    french = [{**records[0], "chunk_id": "f1", "jort_number": "32"}, {**records[1], "chunk_id": "f2", "publication_year": 2020}]
    same = np.array([[1.0, 0.0], [1.0, 0.0]])
    assert pair(records, same, french, same) == {"a1": ("f1", 1.0)}  # f2 is a later reprint
    assert pair(records, same, french, same[:, ::-1]) == {}
    assert missing_in_french(records, []) == {("loi", "2018-20")} and not missing_in_french(records, french)


def test_articles_of_a_rewritten_code_become_passages():
    long = "الفصل الأول - يعوض الكتاب الرابع بما يلي: " + "نص " * 40 + "".join(f"\n\nالفصل {n}: " + "حكم " * 200 for n in (415, 416, 417))
    passage = {"chunk_id": "x:L1:article:L2:3", "original_text": long, "article_number": "1"}
    pieces = split_inner_articles(passage)
    assert [p["chunk_id"].rsplit(":", 1)[1] for p in pieces] == ["301", "302", "303", "304"]
    assert pieces[1]["original_text"].startswith("الفصل 415") and pieces[1]["article_number"] == "1"
    assert split_inner_articles(passage | {"original_text": "الفصل 1 قصير"}) == [passage | {"original_text": "الفصل 1 قصير"}]
