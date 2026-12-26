import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from contextlib import asynccontextmanager

from fastapi import FastAPI
from langgraph.checkpoint.memory import InMemorySaver

from app.main import lifespan


class LifespanTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_graph_with_isolated_resources(self):
        @asynccontextmanager
        async def offline_checkpointer(*, setup):
            self.assertTrue(setup)
            yield InMemorySaver()

        application = FastAPI()
        client = AsyncMock()
        with patch("app.main.postgres_checkpointer", offline_checkpointer), patch(
                "app.main.create_elasticsearch_client", return_value=client):
            async with lifespan(application):
                self.assertIs(application.state.elasticsearch, client)
                self.assertIn("llm", application.state.graph.nodes)
            client.close.assert_awaited_once()


    async def test_initializes_checkpoints_before_building_graph(self):
        application = FastAPI()
        context = MagicMock()
        context.__aenter__ = AsyncMock()
        context.__aexit__ = AsyncMock(return_value=False)
        saver = context.__aenter__.return_value
        with patch('app.main.postgres_checkpointer', return_value=context) as factory, \
             patch('app.main.build_graph') as build:
            async with lifespan(application):
                factory.assert_called_once_with(setup=True)
                context.__aenter__.assert_awaited_once()
                build.assert_called_once()
                args, kwargs = build.call_args
                self.assertEqual(args, ())
                self.assertIs(kwargs["checkpointer"], saver)
                registered_tools = kwargs["tools"]
                self.assertEqual(
                    {tool.name for tool in registered_tools},
                    {
                        "search_legal_documents",
                        "lookup_legal_reference",
                        "read_legal_document",
                        "web_search",
                        "search_official_sources",
                        "fetch_web_page",
                        "trace_article_history",
                        "prepare_letter",
                    },
                )
                self.assertEqual(len(registered_tools), 8)
                self.assertIs(application.state.graph, build.return_value)
            context.__aexit__.assert_awaited_once()

    async def test_initialization_failure_prevents_serving_requests(self):
        application = FastAPI()
        context = MagicMock()
        context.__aenter__ = AsyncMock(side_effect=RuntimeError('setup failed'))
        with patch('app.main.postgres_checkpointer', return_value=context), \
             patch('app.main.build_graph') as build:
            with self.assertRaisesRegex(RuntimeError, 'setup failed'):
                async with lifespan(application):
                    self.fail('Application started without checkpoint tables')
            build.assert_not_called()
