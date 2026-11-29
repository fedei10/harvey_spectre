from elasticsearch import AsyncElasticsearch



from app.config import settings


def create_elasticsearch_client() -> AsyncElasticsearch:
    """
    Create an Elasticsearch client instance.

    Returns:
        AsyncElasticsearch: An instance of the Elasticsearch client.
    """
    return AsyncElasticsearch(
        hosts=[settings.ELASTICSEARCH_URL],
        request_timeout=settings.ELASTICSEARCH_REQUEST_TIMEOUT,
    )