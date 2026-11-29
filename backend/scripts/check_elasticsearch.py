import asyncio

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)


async def main():
    client = create_elasticsearch_client()

    try:
        info = await client.info()
        health = await client.cluster.health()

        print("Elasticsearch connected successfully")
        print(f"Version: {info['version']['number']}")
        print(f"Cluster: {info['cluster_name']}")
        print(f"Health: {health['status']}")

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())