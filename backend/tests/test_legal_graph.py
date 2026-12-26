"""Phase VIII: instruments, relations, versions, status, conflicts, citations."""
from datetime import date

import pytest

from app.schemas.legal_segment import LegalSegment
from app.ai_engineering.legal_rag import legal_graph as lg


def seg(parent: str, kind: str, text: str, year: int, title: str | None = None, n: int = 1, **extra) -> LegalSegment:
    issue = parent.split("/")[3].split(":")[0]
    return LegalSegment(
        id=f"{parent}:{kind}:L{n}:1", parent_id=parent, part=1, corpus="journal-officiel", kind=kind, lang="fr",
        text_lang="fr", year=year, issue=issue, source_path=f"journal-officiel/fr/{year}/{issue}.md",
        page_range=[1, 1], source_line_ranges=[dict(page=1, start_line=1, end_line=2)], title=title, text=text, **extra,
    )


LAW = "journal-officiel/fr/1999/061:L10"
DECREE = "journal-officiel/fr/2005/010:L20"
REPEAL = "journal-officiel/fr/2016/063:L30"
ORDER = "journal-officiel/fr/2006/011:L40"
LAW_TITLE = "Loi n° 99-71 du 30 juillet 1999, relative au bail commercial."
DECREE_TITLE = "Décret n° 2005-1 du 3 janvier 2005, modifiant la loi n° 99-71 du 30 juillet 1999."
REPEAL_TITLE = "Loi n° 2016-5 du 1er mars 2016, portant abrogation de la loi n° 99-71 du 30 juillet 1999."

CORPUS = [
    seg(LAW, "act", LAW_TITLE, 1999, LAW_TITLE),
    seg(LAW, "article", "Article 5. — Le loyer est révisé tous les trois ans.", 1999, LAW_TITLE, n=2),
    seg(DECREE, "act", DECREE_TITLE, 2005, DECREE_TITLE),
    seg(DECREE, "act_context", f"{DECREE_TITLE}\nVu la loi n° 99-71 du 30 juillet 1999 telle que modifiée par la loi n° 2001-3 du 2 janvier 2001 ;", 2005, DECREE_TITLE, n=3),
    seg(DECREE, "article", "Article premier. — L'article 5 de la loi n° 99-71 du 30 juillet 1999 est modifié comme suit : "
        "« Le loyer est révisé tous les cinq ans. » Le présent décret entre en vigueur à compter du 1er février 2005.",
        2005, DECREE_TITLE, n=4),
    seg(REPEAL, "act", REPEAL_TITLE, 2016, REPEAL_TITLE),
    seg(ORDER, "act", "Arrêté du ministre des finances du 2 mai 2006, modifiant la loi n° 99-71 du 30 juillet 1999.", 2006,
        "Arrêté du ministre des finances du 2 mai 2006, modifiant la loi n° 99-71 du 30 juillet 1999.",
        instrument_type="arrete", issuer="Ministère des finances"),
]


@pytest.fixture(scope="module")
def graph():
    return lg.build_graph(CORPUS)


def test_instruments_are_identified_with_and_without_numbers(graph):
    assert {"loi:1999-71", "decret:2005-1", "loi:2016-5", "arrete:2006-05-02:ministère-des-finances"} == set(graph.instruments)
    assert graph.instruments["loi:1999-71"].signed == date(1999, 7, 30)
    assert graph.instruments["loi:1999-71"].authority > graph.instruments["decret:2005-1"].authority


def test_relations_from_titles_visas_and_articles(graph):
    edges = {(r.source, r.target, r.kind) for r in graph.relations}
    assert ("decret:2005-1", "loi:1999-71", "amends") in edges
    assert ("decret:2005-1", "loi:1999-71", "cites") in edges
    assert ("decret:2005-1", "loi:2001-3", "cites") in edges  # passive mention is not an amendment
    assert ("loi:2016-5", "loi:1999-71", "repeals") in edges
    replacement = next(r for r in graph.relations if r.kind == "replaces_article")
    assert (replacement.article, replacement.text, replacement.effective) == ("5", "Le loyer est révisé tous les cinq ans.", date(2005, 2, 1))


def test_status_and_article_versions_over_time(graph):
    before = graph.status("loi:1999-71", date(2004, 1, 1))
    assert before["in_force"] is None and before["amended_by"] == []
    after = graph.status("loi:1999-71", date(2017, 1, 1))
    assert after["in_force"] is None and after["repealed_by"] == []
    assert "loi:2016-5" in after["undated"]
    assert graph.article_as_of("loi:1999-71", "5", date(2004, 12, 31)) is None
    assert graph.article_as_of("loi:1999-71", "5", date(2010, 1, 1))["text"] == "Le loyer est révisé tous les cinq ans."


def test_conflicts_citations_and_notes(graph):
    kinds = {(c["kind"], c.get("source")) for c in graph.conflicts()}
    assert ("hierarchy", "decret:2005-1") in kinds and ("hierarchy", "arrete:2006-05-02:ministère-des-finances") in kinds
    checked = graph.validate_citations("Selon la loi n° 99-71 et la loi n° 2030-9 …")
    assert [(c["id"], c["known"]) for c in checked] == [("loi:1999-71", True), ("loi:2030-9", False)]
    assert any("date d’effet inconnue" in n and "loi:2016-5" in n for n in graph.uncertainty_notes(["loi:1999-71"]))


def test_effective_date_rules():
    assert lg.effective_date("entrera en vigueur à compter du 1er janvier 2020.", date(2019, 5, 1)) == date(2020, 1, 1)
    assert lg.effective_date("entre en vigueur dès sa publication.", date(2019, 5, 1)) == date(2019, 5, 1)
    assert lg.effective_date("Texte sans clause.", None) is None


@pytest.mark.asyncio
async def test_research_answer_carries_legal_status_notes(graph):
    from app.ai_engineering.agent.research import build_research_graph
    from app.schemas.legal_search import LegalSearchHit

    article = CORPUS[1]
    hit = LegalSearchHit(chunk_id=article.id, parent_id=LAW, score=1.0, kind="article", title=LAW_TITLE,
                         document_type="loi", law_number="99-71", article_number="5", original_text=article.text,
                         publication_year=1999, jort_number="61", source_path="x", page_range=[1], source_line_ranges=[])

    class One:
        async def search(self, query, top_k=5):
            return [hit]

    async def status(ids):
        return graph.uncertainty_notes(ids)

    state = await build_research_graph(One(), legal_status=status).ainvoke({"question": "article 5 de la loi n° 99-71"})
    assert "loi:2016-5" in state["answer"] and "date d’effet inconnue" in state["answer"]
