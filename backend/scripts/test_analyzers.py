import asyncio

from app.core.data_config import ElasticsearchSettings

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)


async def main():

    settings = ElasticsearchSettings()
    client = create_elasticsearch_client()

    analyzers = [
        "standard",
        "french",
        "legal_french",
        "legal_phrase"
    ]

    try:

        while True:

            text = input("\nEnter legal text: ")

            if text.lower() == "exit":
                break

            for analyzer in analyzers:

                response = await client.indices.analyze(
                    index=settings.ELASTICSEARCH_INDEX,
                    analyzer=analyzer,
                    text=text
                )

                tokens = [
                    token["token"]
                    for token in response["tokens"]
                ]

                print(f"\nAnalyzer: {analyzer}")
                print(tokens)

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())