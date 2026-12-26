import asyncio
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.ai_engineering.agent.graph import build_graph
from app.api.v1.chatbot import _record
from app.infrastructure.postgres.conversations import ConversationStore, title_from
from app.main import app
from app.services.chat import drop_last_turn
from tests.test_agent_tools import signed_in


class DropLastTurnTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.graph = build_graph(checkpointer=InMemorySaver(), tools=[])
        self.config = {"configurable": {"thread_id": "t1"}}

    async def seed(self, *messages):
        await self.graph.aupdate_state(self.config, {"messages": list(messages)})

    async def texts(self):
        state = await self.graph.aget_state(self.config)
        return [m.text for m in state.values.get("messages", [])]

    async def test_removes_the_resent_question_and_its_answer(self):
        await self.seed(HumanMessage("q1"), AIMessage("a1"), HumanMessage("q2"), AIMessage("a2"))
        await drop_last_turn(self.graph, self.config, "q2")
        self.assertEqual(await self.texts(), ["q1", "a1"])

    async def test_removing_the_only_turn_leaves_an_empty_thread(self):
        await self.seed(HumanMessage("q1"), AIMessage("a1"))
        await drop_last_turn(self.graph, self.config, " q1 ")
        self.assertEqual(await self.texts(), [])

    async def test_a_different_question_is_a_new_turn(self):
        await self.seed(HumanMessage("q1"), AIMessage("a1"))
        await drop_last_turn(self.graph, self.config, "other")
        self.assertEqual(await self.texts(), ["q1", "a1"])

    async def test_empty_thread_is_left_alone(self):
        await drop_last_turn(self.graph, self.config, "q1")
        self.assertEqual(await self.texts(), [])


class ConversationIndexRouteTests(unittest.TestCase):
    def setUp(self):
        signed_in(self)
        self.client = TestClient(app)  # no context manager: the real lifespan stays off
        self.addCleanup(setattr, app.state, "conversations", None)
        self.store = AsyncMock()
        app.state.conversations = self.store

    def test_unconfigured_index_is_503(self):
        app.state.conversations = None
        self.assertEqual(self.client.get("/v1/conversations").status_code, 503)

    def test_lists_the_signed_in_users_conversations(self):
        when = datetime(2026, 1, 2, tzinfo=timezone.utc)
        self.store.list.return_value = [
            {"conversation_id": "c1", "title": "Bail", "updated_at": when}
        ]
        body = self.client.get("/v1/conversations").json()
        self.assertEqual(body[0]["conversation_id"], "c1")
        self.assertEqual(self.store.list.await_args.kwargs["user_id"], "alice")

    def test_rename_reports_unknown_conversations(self):
        self.store.rename.return_value = False
        response = self.client.patch("/v1/conversations/c1", json={"title": "Nouveau"})
        self.assertEqual(response.status_code, 404)
        self.store.rename.return_value = True
        response = self.client.patch("/v1/conversations/c1", json={"title": "Nouveau"})
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.patch("/v1/conversations/c1", json={"title": " "}).status_code, 422)

    def test_delete_also_unlists_the_conversation(self):
        graph = build_graph(checkpointer=InMemorySaver(), tools=[])
        previous = getattr(app.state, "graph", None)
        app.state.graph = graph
        self.addCleanup(setattr, app.state, "graph", previous)
        self.assertEqual(self.client.delete("/v1/conversations/c1").status_code, 204)
        self.assertEqual(
            self.store.remove.await_args.kwargs,
            {"user_id": "alice", "conversation_id": "c1"},
        )


class RecordTests(unittest.IsolatedAsyncioTestCase):
    async def test_index_failures_never_block_the_chat(self):
        store = AsyncMock()
        store.touch.side_effect = OSError("db down")
        await _record(store, "alice", "c1", "Bonjour")
        await _record(None, "alice", "c1", "Bonjour")

    def test_title_collapses_whitespace_and_is_bounded(self):
        self.assertEqual(title_from("  Mon   bail\n expire "), "Mon bail expire")
        self.assertEqual(len(title_from("x" * 500)), 80)


class ConversationStoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_reads_the_dict_rows_of_the_shared_pool(self):
        row = {"conversation_id": "c1", "title": "Bail", "updated_at": datetime(2026, 1, 2)}
        conn = AsyncMock()
        conn.execute.return_value.fetchall.return_value = [row]
        pool = MagicMock()
        pool.connection.return_value.__aenter__.return_value = conn
        self.assertEqual(await ConversationStore(pool).list(user_id="alice"), [row])
