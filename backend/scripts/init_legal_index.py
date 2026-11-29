import asyncio

from app.core.data_config import ElasticsearchSettings

from app.infrastructure.elasticsearch.client import create_elasticsearch_client

from app.infrastructure.elasticsearch.index import (
    create_legal_index,
)


async def main():

    settings = ElasticsearchSettings()
    client = create_elasticsearch_client()

    try:
        created = await create_legal_index(client)

        if created:
            print(
                f"Index created: "
                f"{settings.ELASTICSEARCH_INDEX}"
            )
        else:
            print(
                f"Index already exists: "
                f"{settings.ELASTICSEARCH_INDEX}"
            )

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
