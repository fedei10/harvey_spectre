import asyncio
import json
import unittest
from unittest.mock import AsyncMock

import httpx
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.ai_engineering.agent.graph import build_graph
from app.ai_engineering.agent.tools.legal_documents import (
    create_lookup_legal_reference_tool,
    create_read_legal_document_tool,
)
from app.ai_engineering.agent.tools.web_page import create_fetch_web_page_tool
from app.ai_engineering.agent.tools.web_search import create_official_search_tool
from app.api.auth import current_user
from app.infrastructure.providers.freellm_search import WebSearchResponse, WebSearchResult
from app.infrastructure.providers.web_page import SafeWebPageFetcher, extract_text
from app.main import app
from app.services.chat import conversation_messages


def source(chunk_id="c1", **extra):
    return {
        "chunk_id": chunk_id,
        "parent_id": "p1",
        "title": "Loi n° 99-71",
        "kind": "article",
        "law_number": "99-71",
        "article_number": "1",
        "original_text": "Texte de l'article.",
        "publication_year": 1999,
        "jort_number": "61",
        "source_path": "jort/1999/61.pdf",
        "page_range": [3],
        "source_line_ranges": [{"page": 3, "start_line": 1, "end_line": 9}],
        **extra,
    }


def es_response(*sources):
    return {"hits": {"hits": [{"_source": s, "_score": None} for s in sources]}}


def signed_in(test, user_id="alice"):
    async def user():
        return {"id": user_id, "role": "user"}

    app.dependency_overrides[current_user] = user
    test.addCleanup(app.dependency_overrides.pop, current_user, None)


class LegalDocumentToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_lookup_filters_on_exact_fields_and_returns_evidence(self):
        client = AsyncMock()
        client.search.return_value = es_response(source())
        tool = create_lookup_legal_reference_tool(client, "legal")
        output = json.loads(await tool.ainvoke({"law_number": " 99-71 ", "article_number": "1"}))
        filters = client.search.await_args.kwargs["query"]["bool"]["filter"]
        self.assertIn({"term": {"law_number": "99-71"}}, filters)
        self.assertIn({"terms": {"article_number": ["1", "premier", "Premier", "1er", "PREMIER"]}},
                      filters[1]["bool"]["should"])
        self.assertIn({"term": {"collection": "legal"}}, filters)
        self.assertEqual(output["status"], "ok")
        self.assertEqual(output["evidence"][0]["citation_id"], "c1")

    async def test_lookup_rejects_empty_and_article_only_references(self):
        tool = create_lookup_legal_reference_tool(AsyncMock(), "legal")
        for args in ({}, {"law_number": "  "}, {"article_number": "5"}):
            with self.assertRaises(Exception, msg=str(args)):
                await tool.ainvoke(args)

    async def test_read_returns_the_articles_around_the_anchor(self):
        # Every article is part 1 of itself: only the line in the id gives the order.
        ids = [f"p1:article:L{line}:1" for line in (5, 40, 100, 200)]
        client = AsyncMock()
        client.search.side_effect = [
            es_response({"parent_id": "p1"}),
            {"hits": {"hits": [{"_id": i, "_source": {"chunk_index": 1}} for i in sorted(ids)]}},
            es_response(source(ids[3]), source(ids[1]), source(ids[2])),
        ]
        tool = create_read_legal_document_tool(client, "legal")
        output = json.loads(await tool.ainvoke({"citation_id": ids[2], "before": 1, "after": 1}))
        self.assertEqual([e["citation_id"] for e in output["evidence"]], ids[1:])
        wanted = client.search.await_args_list[2].kwargs["query"]["bool"]["filter"][0]
        self.assertEqual(wanted, {"terms": {"chunk_id": ids[1:]}})

    async def test_read_unknown_citation_has_no_matches(self):
        client = AsyncMock()
        client.search.return_value = es_response()
        tool = create_read_legal_document_tool(client, "legal")
        output = json.loads(await tool.ainvoke({"citation_id": "missing"}))
        self.assertEqual(output["status"], "no_matches")
        client.search.assert_awaited_once()


class OfficialSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_keeps_only_allowlisted_domains(self):
        client = AsyncMock()
        client.search.return_value = WebSearchResponse(query="q", results=[
            WebSearchResult("JORT", "https://www.iort.gov.tn/jort", "a"),
            WebSearchResult("Look-alike", "https://legislation.tn.example.com/x", "b"),
            WebSearchResult("Portail", "https://legislation.tn/fr/loi", "c"),
        ])
        tool = create_official_search_tool(client)
        output = json.loads(await tool.ainvoke({"query": "code du travail", "max_results": 5}))
        self.assertIn("site:legislation.tn", client.search.await_args.kwargs["query"])
        self.assertEqual(
            [r["url"] for r in output["results"]],
            ["https://www.iort.gov.tn/jort", "https://legislation.tn/fr/loi"],
        )


def fetcher(handler, addresses=("93.184.216.34",)):
    async def resolve(host):
        return list(addresses)

    return SafeWebPageFetcher(resolve=resolve, transport=httpx.MockTransport(handler))


class WebPageTests(unittest.IsolatedAsyncioTestCase):
    async def test_pins_vetted_address_and_extracts_text(self):
        seen = []

        def handler(request):
            seen.append(request)
            return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=(
                "<html><head><title> Loi  99-71 </title><script>steal()</script></head>"
                "<body><nav>menu</nav><h1>Article 1</h1><p>Le code s'applique.</p></body></html>"
            ))

        tool = create_fetch_web_page_tool(fetcher(handler))
        output = json.loads(await tool.ainvoke({"url": "https://legislation.tn/loi?id=1"}))
        request = seen[0]
        self.assertEqual(request.url.host, "93.184.216.34")
        self.assertEqual(request.url.query, b"id=1")
        self.assertEqual(request.headers["host"], "legislation.tn")
        self.assertEqual(request.extensions["sni_hostname"], "legislation.tn")
        self.assertEqual(output["title"], "Loi 99-71")
        self.assertEqual(output["content"], "Article 1\nLe code s'applique.")

    async def test_rejects_private_and_malformed_targets(self):
        def handler(request):
            raise AssertionError("no request may be sent")

        cases = {
            "http://127.0.0.1/": ("127.0.0.1",),
            "http://metadata.internal/": ("169.254.169.254",),
            "http://mixed.example/": ("93.184.216.34", "10.0.0.5"),
            "http://mapped.example/": ("::ffff:127.0.0.1",),
            "http://cgnat.example/": ("100.64.0.1",),
            "http://example.com:8080/": ("93.184.216.34",),
            "http://user:pw@example.com/": ("93.184.216.34",),
            "file:///etc/passwd": ("93.184.216.34",),
        }
        for url, addresses in cases.items():
            tool = create_fetch_web_page_tool(fetcher(handler, addresses))
            output = json.loads(await tool.ainvoke({"url": url}))
            self.assertEqual(output["status"], "error", url)

    async def test_redirect_to_private_address_is_refused(self):
        async def resolve(host):
            return ["10.0.0.1"] if host == "internal.example" else ["93.184.216.34"]

        def handler(request):
            return httpx.Response(302, headers={"location": "http://internal.example/admin"})

        tool = create_fetch_web_page_tool(
            SafeWebPageFetcher(resolve=resolve, transport=httpx.MockTransport(handler))
        )
        output = json.loads(await tool.ainvoke({"url": "http://public.example/"}))
        self.assertEqual(output["status"], "error")
        self.assertIn("public", output["reason"])

    async def test_rejects_binary_content(self):
        def handler(request):
            return httpx.Response(200, headers={"content-type": "application/zip"}, content=b"%PDF")

        tool = create_fetch_web_page_tool(fetcher(handler))
        output = json.loads(await tool.ainvoke({"url": "https://legislation.tn/x.pdf"}))
        self.assertIn("application/zip", output["reason"])

    def test_plain_text_is_cleaned(self):
        self.assertEqual(extract_text("  a  b \n\n c ", "text/plain"), ("", "a b\nc"))


class ConversationMessageTests(unittest.TestCase):
    def test_groups_tool_calls_and_text_into_one_reply(self):
        messages = [
            HumanMessage("Bonjour", id="u1"),
            AIMessage("", id="a1", tool_calls=[{"name": "web_search", "id": "t1", "args": {"query": "x"}}]),
            ToolMessage('{"status": "ok"}', tool_call_id="t1", name="web_search"),
            AIMessage("Réponse.", id="a2"),
            HumanMessage("Encore", id="u2"),
            AIMessage("", id="a3", tool_calls=[{"name": "web_search", "id": "t2", "args": {}}]),
        ]
        result = conversation_messages(messages)
        self.assertEqual([m["role"] for m in result], ["user", "assistant", "user", "assistant"])
        self.assertEqual(result[1]["text"], "Réponse.")
        self.assertEqual(result[1]["tools"][0]["output"], {"status": "ok"})
        self.assertEqual(result[1]["tools"][0]["state"], "complete")
        self.assertEqual(result[3]["tools"][0]["state"], "error")


class ConversationRouteTests(unittest.TestCase):
    def test_reads_and_deletes_only_the_users_thread(self):
        graph = build_graph(checkpointer=InMemorySaver(), tools=[])
        previous = getattr(app.state, "graph", None)
        app.state.graph = graph
        self.addCleanup(setattr, app.state, "graph", previous)
        signed_in(self)
        for user, text in (("alice", "Salut"), ("bob", "Secret")):
            thread = {"configurable": {"thread_id": json.dumps([user, "c1"])}}
            asyncio.run(graph.aupdate_state(thread, {"messages": [HumanMessage(text)]}))

        client = TestClient(app)  # no context manager: the real lifespan stays off
        self.assertEqual(client.get("/v1/conversations/c1").json()["messages"][0]["text"], "Salut")
        self.assertEqual(client.get("/v1/conversations/other").json()["messages"], [])
        self.assertEqual(client.delete("/v1/conversations/c1").status_code, 204)
        self.assertEqual(client.get("/v1/conversations/c1").json()["messages"], [])
        bob = asyncio.run(graph.aget_state(
            {"configurable": {"thread_id": json.dumps(["bob", "c1"])}}
        ))
        self.assertEqual(bob.values["messages"][0].text, "Secret")


class FeedbackRouteTests(unittest.TestCase):
    def setUp(self):
        signed_in(self)
        self.client = TestClient(app)
        self.payload = {"conversation_id": "c1", "message_id": "m1", "rating": 1}
        self.addCleanup(setattr, app.state, "feedback", None)

    def test_unconfigured_store_is_503(self):
        app.state.feedback = None
        self.assertEqual(self.client.post("/v1/feedback", json=self.payload).status_code, 503)

    def test_saves_rating_for_the_signed_in_user(self):
        store = AsyncMock()
        app.state.feedback = store
        self.assertEqual(self.client.post("/v1/feedback", json=self.payload).status_code, 204)
        self.assertEqual(store.save.await_args.kwargs["user_id"], "alice")
        bad = self.client.post("/v1/feedback", json={**self.payload, "rating": 0})
        self.assertEqual(bad.status_code, 422)
