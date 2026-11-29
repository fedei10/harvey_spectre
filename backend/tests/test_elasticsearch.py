import os
import unittest
from unittest.mock import AsyncMock, patch

from app.infrastructure.elasticsearch.client import create_elasticsearch_client
from app.infrastructure.elasticsearch.index import INDEX_MAPPINGS, INDEX_SETTINGS, create_legal_index


class ElasticsearchTests(unittest.IsolatedAsyncioTestCase):
    def test_client_honors_environment(self):
        with patch.dict(os.environ, ELASTICSEARCH_URL="http://localhost:19200",
                        ELASTICSEARCH_REQUEST_TIMEOUT="11"), patch(
                "app.infrastructure.elasticsearch.client.AsyncElasticsearch") as constructor:
            self.assertIs(create_elasticsearch_client(), constructor.return_value)
        constructor.assert_called_once_with(hosts=["http://localhost:19200"], request_timeout=11.0)

    async def test_index_creation_and_existing_index(self):
        client = AsyncMock()
        with patch.dict(os.environ, ELASTICSEARCH_INDEX="test_legal"):
            client.indices.exists.return_value = True
            self.assertFalse(await create_legal_index(client))
            client.indices.create.assert_not_awaited()
            client.indices.exists.return_value = False
            self.assertTrue(await create_legal_index(client))
            client.indices.exists.assert_awaited_with(index="test_legal")
            client.indices.create.assert_awaited_once_with(
                index="test_legal", settings=INDEX_SETTINGS, mappings=INDEX_MAPPINGS)

    def test_analyzers_and_strict_mapping(self):
        analyzers = INDEX_SETTINGS["analysis"]["analyzer"]
        self.assertEqual(analyzers["legal_french"]["filter"], [
            "legal_french_elision", "lowercase", "legal_french_stemmer", "asciifolding"])
        self.assertEqual(analyzers["legal_phrase"]["filter"], ["lowercase", "asciifolding"])
        self.assertEqual(INDEX_MAPPINGS["dynamic"], "strict")
        for field in ("title", "content"):
            mapping = INDEX_MAPPINGS["properties"][field]
            self.assertEqual(mapping["analyzer"], "legal_french")
            self.assertEqual(mapping["fields"]["phrase"]["analyzer"], "legal_phrase")
