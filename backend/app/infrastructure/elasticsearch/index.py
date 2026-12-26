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

        # Identity
        "chunk_id": {"type": "keyword"},
        "document_id": {"type": "keyword"},
        "parent_id": {"type": "keyword"},
        "chunk_index": {"type": "integer"},

        # Content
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

        "original_text": {
            "type": "text",
            "index": False
        },

        "content_hash": {"type": "keyword"},

        # Classification
        "collection": {"type": "keyword"},
        "corpus": {"type": "keyword"},
        "kind": {"type": "keyword"},

        # Legal metadata
        "document_type": {"type": "keyword"},
        "law_number": {"type": "keyword"},
        "article_number": {"type": "keyword"},
        "provision_refs": {"type": "keyword"},
        "provision_links": {"type": "object", "enabled": False},

        "issuer": {
            "type": "text",
            "analyzer": "legal_french",
            "fields": {
                "raw": {
                    "type": "keyword",
                    "ignore_above": 1024
                }
            }
        },

        "section": {
            "type": "text",
            "analyzer": "legal_french"
        },

        "tracking_id": {"type": "keyword"},

        "enacting_formula": {
            "type": "text",
            "index": False
        },

        "claim_number": {"type": "keyword"},
        "governorate": {"type": "keyword"},

        # Language
        "language": {"type": "keyword"},
        "source_language": {"type": "keyword"},

        # Publication
        "publication_date": {
            "type": "date",
            "format": "strict_date"
        },

        "publication_year": {"type": "integer"},
        "jort_number": {"type": "keyword"},

        # Provenance
        "page_number": {"type": "integer"},
        "page_range": {"type": "integer"},
        "source_path": {"type": "keyword"},

        "source_url": {
            "type": "keyword",
            "index": False,
            "doc_values": False
        },

        "source_line_ranges": {
            "type": "object",
            "enabled": False
        },

        # Quality metadata
        "review_flags": {"type": "keyword"},
        "ingestion_reasons": {"type": "keyword"},

        # Additional metadata
        "source_metadata": {
            "type": "object",
            "enabled": False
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
