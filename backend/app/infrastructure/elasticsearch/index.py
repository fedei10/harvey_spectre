from elasticsearch import AsyncElasticsearch
from app.core.data_config import ElasticsearchSettings


# Elasticsearch index settings
INDEX_SETTINGS = {
    "number_of_shards": 1,
    "number_of_replicas": 0,

    "analysis": {
        "filter": {
            "legal_french_elision": {
                "type": "elision",
                "articles_case": True,
                "articles": [
                    "l", "m", "t", "qu", "n",
                    "s", "j", "d", "c",
                    "jusqu", "quoiqu",
                    "lorsqu", "puisqu"
                ]
            },

            "legal_french_stemmer": {
                "type": "stemmer",
                "language": "light_french"
            }
        },

        "analyzer": {
            "legal_french": {
                "type": "custom",
                "tokenizer": "standard",

                "filter": [
                    "legal_french_elision",
                    "lowercase",
                    "legal_french_stemmer",
                    "asciifolding"
                ]
            },

            "legal_phrase": {
                "type": "custom",
                "tokenizer": "standard",

                "filter": [
                    "lowercase",
                    "asciifolding"
                ]
            }
        }
    }
}


INDEX_MAPPINGS = {
    "dynamic": "strict",

    "properties": {

        "chunk_id": {
            "type": "keyword"
        },

        "document_id": {
            "type": "keyword"
        },

        "parent_id": {
            "type": "keyword"
        },

        "title": {
            "type": "text",
            "analyzer": "legal_french",

            "fields": {
                "phrase": {
                    "type": "text",
                    "analyzer": "legal_phrase"
                },
                "raw": {
                    "type": "keyword",
                    "ignore_above": 1024
                }
            }
        },

        "content": {
            "type": "text",
            "analyzer": "legal_french",

            "fields": {
                "phrase": {
                    "type": "text",
                    "analyzer": "legal_phrase"
                }
            }
        },

        "document_type": {
            "type": "keyword"
        },

        "law_number": {
            "type": "keyword"
        },

        "article_number": {
            "type": "keyword"
        },

        "language": {
            "type": "keyword"
        },

        "publication_date": {
            "type": "date",
            "format": "strict_date"
        },

        "jort_number": {
            "type": "keyword"
        },

        "page_number": {
            "type": "integer"
        },

        "chunk_index": {
            "type": "integer"
        },

        "source_url": {
            "type": "keyword",
            "index": False,
            "doc_values": False
        },

        "content_hash": {
            "type": "keyword"
        }
    }
}


# Index creation

async def create_legal_index(
    client: AsyncElasticsearch
) -> bool:

    index_name = ElasticsearchSettings().ELASTICSEARCH_INDEX

    exists = await client.indices.exists(
        index=index_name
    )

    if exists:
        return False

    await client.indices.create(
        index=index_name,
        settings=INDEX_SETTINGS,
        mappings=INDEX_MAPPINGS
    )

    return True
