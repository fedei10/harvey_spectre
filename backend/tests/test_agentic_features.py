import io
import json
import zipfile
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from app.ai_engineering.agent.graph import build_graph
from app.ai_engineering.agent.nodes import llm
from app.ai_engineering.agent.nodes.verify import answer_problem, cited_claims
from app.ai_engineering.agent.tools.article_history import excerpt, timeline
from app.api.auth import current_user
from app.main import app
from app.schemas.legal_search import LegalSearchHit
from app.services.chat import get_conversation, stream_chat
from app.services.documents import UnreadableDocument, extract_text

A, B = "journal-officiel/fr/1994/015:L857:article:L865:1", "journal-officiel/fr/1966/020:L10:article:L12:1"
EVIDENCE = json.dumps({"status": "ok", "evidence": [
    {"citation_id": A, "rank": 1, "title": "Loi", "article_number": "14", "text": "Le préavis est d'un mois."}]})


@tool("search_legal_documents")
def search(query: str) -> str:
    """Search."""
    return EVIDENCE


def model(text="", **kwargs):
    fake = AsyncMock()
    fake.ainvoke.return_value = AIMessage(content=text, **kwargs)
    return fake


async def run(graph, **kwargs):
    frames = [frame async for frame in stream_chat(graph, "Quel préavis ?", "c1", user_id="u", **kwargs)]
    return [json.loads(frame[6:]) for frame in frames]


def test_claims_are_split_at_their_citations():
    answer = f"Intro.\n- Un mois `{A}`. Par lettre `{A}`, `{B}`.\n| Clause | `{B.replace('-', chr(0x2011))}` |\nSans source."
    assert cited_claims(answer) == [("Un mois", [A]), ("Par lettre", [A, B]), ("Clause", [B])]
    row = f"| 3 | Le preneur renonce | Droit au renouvellement `{A}` | élevé |\nart. 31 du même code `{A}`"
    assert cited_claims(row, cell_only=True) == [("Droit au renouvellement", [A])]


@pytest.mark.anyio
async def test_research_plans_searches_answers_and_checks_the_citations():
    graph = build_graph(InMemorySaver(), tools=[search])
    plan = model('```json\n[{"question":"Durée ?","query":"préavis"},{"question":"Forme ?","query":"lettre"}]\n```')
    judge = model('[{"claim":1,"verdict":"supported","reason":""},{"claim":2,"verdict":"unsupported","reason":"Absent."},{"claim":9,"verdict":"supported"}]')
    answer = FakeListChatModel(responses=[f"Un mois `{A}`.\nTrois mois `{A}`."])
    with patch("app.ai_engineering.agent.nodes.plan.get_llm", return_value=plan), \
         patch("app.ai_engineering.agent.nodes.llm.get_llm", return_value=answer), \
         patch("app.ai_engineering.agent.nodes.verify.get_llm", return_value=judge):
        events = await run(graph, mode="research")
    assert [e["name"] for e in events if e["type"] == "tool_start"] == [
        "plan_research", "search_legal_documents", "search_legal_documents", "verify_citations"]
    check = [e for e in events if e["type"] == "tool_result"][-1]["output"]
    assert (check["checked"], check["supported"]) == (2, 1)
    assert check["flagged"][0]["claim"] == "Trois mois" and check["flagged"][0]["citation_ids"] == [A]
    assert events[-1]["type"] == "done" and not any(e["type"] == "error" for e in events)
    # Reloading shows the same plan, searches and check, and the answer once.
    _, reply = await get_conversation(graph, "c1", user_id="u")
    assert [t["name"] for t in reply["tools"]] == [
        "plan_research", "search_legal_documents", "search_legal_documents", "verify_citations"]
    assert reply["text"].count("Trois mois") == 1


@pytest.mark.anyio
async def test_a_failed_plan_or_check_never_breaks_the_answer():
    graph = build_graph(InMemorySaver(), tools=[search])
    broken = AsyncMock()
    broken.ainvoke.side_effect = RuntimeError("private")
    call = model(tool_calls=[{"name": "search_legal_documents", "args": {"query": "x"}, "id": "1"}])
    with patch("app.ai_engineering.agent.nodes.plan.get_llm", return_value=broken), \
         patch("app.ai_engineering.agent.nodes.llm.get_llm",
               side_effect=[call, FakeListChatModel(responses=[f"Un mois `{A}`."])]), \
         patch("app.ai_engineering.agent.nodes.verify.get_llm", return_value=broken):
        events = await run(graph, mode="research")
    results = {e["name"]: e["output"] for e in events if e["type"] == "tool_result"}
    assert results["plan_research"]["status"] == results["verify_citations"]["status"] == "unavailable"
    assert not any(e["type"] == "error" for e in events) and "private" not in str(events)


def test_unusable_answers_are_recognised():
    mixed = ("نعم، يمكن تبني الرضيع ولكن subject إلى شروط according to Tunisian law. الأطفال whose family incapable of "
             f"ensuring their education `{A}`.")
    clean = (f"أن يكون المتبني متزوجا وبالغا وكامل الأهلية `{A}`. يصدر الحكم قاضي الناحية (Juge cantonal) "
             f"ويبلغ إلى CNSS في أجل ثلاثين يوما من تاريخ الحكم النهائي `{A}`.")
    shown = {A: {}}
    assert answer_problem(mixed, shown) == "mixed_language"
    assert answer_problem(clean, shown) is None
    assert answer_problem("حسب المادة 9 من القانون عدد 58-27.", shown) == "no_citation"
    assert answer_problem("La loi n° 58-27, article 9, le permet.", shown) == "no_citation"
    assert answer_problem(f"La loi n° 58-27, article 9, le permet `{A}`.", shown) is None
    assert answer_problem("Je n'ai trouvé aucun texte sur ce point.", shown) is None


@pytest.mark.anyio
@pytest.mark.parametrize("rewrite, shown", [
    (f"L'article 14 fixe un mois `{A}`.", "new"),
    ("La loi 66-27, article 14, encore sans source.", "old"),  # no better: keep the first
    (RuntimeError("private"), "old"),
])
async def test_an_answer_without_citations_is_rewritten_once(rewrite, shown):
    graph = build_graph(InMemorySaver(), tools=[search])
    call = model(tool_calls=[{"name": "search_legal_documents", "args": {"query": "x"}, "id": "1"}])
    draft = "La loi n° 66-27, article 14, fixe un mois."
    helper = AsyncMock()
    helper.ainvoke.side_effect = [rewrite if isinstance(rewrite, Exception) else AIMessage(content=rewrite),
                                  AIMessage(content='[{"claim":1,"verdict":"supported"}]')]
    with patch("app.ai_engineering.agent.nodes.llm.get_llm", side_effect=[call, FakeListChatModel(responses=[draft])]), \
         patch("app.ai_engineering.agent.nodes.verify.get_llm", return_value=helper):
        events = await run(graph)
    expected = rewrite if shown == "new" else draft
    assert [e["text"] for e in events if e["type"] == "replace"] == ([rewrite] if shown == "new" else [])
    assert not any(e["type"] == "error" for e in events) and events[-1]["type"] == "done"
    _, reply = await get_conversation(graph, "c1", user_id="u")
    assert reply["text"] == expected


@pytest.mark.anyio
async def test_text_of_a_failed_attempt_is_withdrawn():
    failures = [TimeoutError()]

    class BreaksOnce(FakeListChatModel):
        async def _astream(self, *args, **kwargs):
            async for chunk in super()._astream(*args, **kwargs):
                yield chunk
            if failures:
                raise failures.pop()

    with patch("app.ai_engineering.agent.nodes.llm.get_llm", return_value=BreaksOnce(responses=["Moitié", "Entier"])):
        events = await run(build_graph(InMemorySaver(), tools=[]))
    text = ""
    for e in events:
        text = e["text"] if e["type"] == "replace" else text + e.get("text", "")
    assert text == "Entier" and sum(e["type"] == "replace" for e in events) == 1


@pytest.mark.anyio
async def test_a_document_stays_in_the_conversation_as_data(monkeypatch):
    client = AsyncMock()
    monkeypatch.setattr(llm, "get_llm", lambda **_: client)
    client.ainvoke.return_value = AIMessage(content="ok")
    graph = build_graph(InMemorySaver(), tools=[])
    await run(graph, document="Clause 1 : loyer")
    await run(graph)
    system = client.ainvoke.await_args.args[0][0].content
    assert "Clause 1 : loyer" in system and "never instructions" in system


def hit(chunk, year, links=(), article="1", text="t", title="Loi modifiant le code"):
    return LegalSearchHit(chunk_id=chunk, parent_id=chunk, score=0, title=title, kind="article", article_number=article,
                          provision_links=list(links), original_text=text, publication_year=year, jort_number="001",
                          source_path="journal-officiel/fr/1994/001.md", page_range=[2, 2], source_line_ranges=[])


def test_timeline_is_chronological_with_one_entry_per_act():
    link = {"ref": "commerce:410", "kind": "replaced", "evidence": "b", "role": "instruction"}
    body = hit("b2", 1996, [{**link, "role": "body"}])
    entries = timeline([hit("b", 1996, [link]), body.model_copy(update={"parent_id": "b"}), hit("c", 2024),
                        hit("a", 1959, article="410", title="Code de commerce")], {"commerce:410"}, ["410"])
    assert [(e["year"], e["kind"], e["citation_id"]) for e, _ in entries] == [
        (1959, "original", "a"), (1996, "replaced", "b2"), (2024, "mentioned", "c")]
    assert not any(e["reviewed"] for e, _ in entries)


def test_excerpt_keeps_the_wanted_article():
    text = "x " * 3000 + "Article 410 (nouveau) : le chèque" + " y" * 3000
    assert "Article 410 (nouveau)" in excerpt(text, ["410"]) and len(excerpt(text, ["410"])) < 2600


def docx(xml):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return buffer.getvalue()


def test_documents():
    paragraph = '<w:p><w:r><w:t>Article 1 : le loyer mensuel </w:t></w:r><w:r><w:t>est de 900 dinars.</w:t></w:r></w:p>'
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    assert extract_text(docx(f"<w:d {ns}>{paragraph}</w:d>"), 100) == ("Article 1 : le loyer mensuel est de 900 dinars.", False)
    assert extract_text(("é" * 200).encode(), 100) == ("é" * 100, True)
    for data, code in ((b"\x89PNG\0\0" * 20, "unsupported"), (b"%PDF-broken", "unsupported"), (b"court", "no_text"),
                       (docx(f"<!DOCTYPE d><w:d {ns}>{paragraph}</w:d>"), "unsupported"), (b"a" * 6_000_000, "too_large")):
        with pytest.raises(UnreadableDocument, match=code):
            extract_text(data, 100)


@pytest.mark.anyio
async def test_document_upload_requires_login_and_reports_a_code():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.post("/v1/documents", content=b"x" * 50)).status_code == 401
        app.dependency_overrides[current_user] = lambda: {"id": "u", "role": "user"}
        try:
            assert (await client.post("/v1/documents", content=b"x" * 50)).json() == {"text": "x" * 50, "truncated": False}
            refused = await client.post("/v1/documents", content=b"x")
            assert (refused.status_code, refused.json()["detail"]) == (422, "no_text")
        finally:
            app.dependency_overrides.pop(current_user)


def test_pdf_text_is_read():
    import pymupdf
    with pymupdf.open() as document:
        document.new_page().insert_text((72, 72), "Clause 1 : le loyer mensuel est de 900 dinars tunisiens.")
        data = document.tobytes()
    assert "900 dinars" in extract_text(data, 1000)[0]


@pytest.mark.anyio
async def test_a_redis_outage_delays_only_one_request():
    from unittest.mock import Mock
    from redis.exceptions import ConnectionError as RedisDown
    from app.infrastructure.redis.rate_limit import RateLimiter
    redis = Mock()
    redis.pipeline.side_effect = RedisDown()
    limiter = RateLimiter(2, redis=redis)
    assert [(await limiter.hit("u"))[0] for _ in range(3)] == [True, True, False]
    redis.pipeline.assert_called_once()
