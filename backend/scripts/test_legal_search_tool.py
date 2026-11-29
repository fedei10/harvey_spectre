
import asyncio
import json

from app.core.data_config import ElasticsearchSettings

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
)

from app.ai_engineering.agent.tools.legal_search import (
    create_legal_search_tool,
)


async def main():

    settings = ElasticsearchSettings()

    client = create_elasticsearch_client()

    try:

        retriever = BM25LegalRetriever(
            client=client,
            index_name=settings.ELASTICSEARCH_INDEX,
        )

        legal_tool = create_legal_search_tool(
            retriever=retriever,
        )

        print("\n--- TOOL NAME ---")
        print(legal_tool.name)

        print("\n--- TOOL DESCRIPTION ---")
        print(legal_tool.description)

        print("\n--- TOOL ARGUMENTS ---")
        print(
            json.dumps(
                legal_tool.args,
                indent=2,
                ensure_ascii=False,
            )
        )

        while True:

            query = input(
                "\nLegal question > "
            ).strip()

            if query.lower() in {"exit", "quit"}:
                break

            if not query:
                continue

            result = await legal_tool.ainvoke({
                "query": query,
                "top_k": 5,
            })

            payload = json.loads(result)

            print("\n--- TOOL RESPONSE ---")

            print(
                json.dumps(
                    payload,
                    indent=2,
                    ensure_ascii=False,
                )
            )

            print("\n--- SUMMARY ---")
            print(f"Status: {payload['status']}")
            print(
                f"Retrieved: "
                f"{payload['retrieved_count']}"
            )
            print(
                f"Evidence included: "
                f"{len(payload['evidence'])}"
            )
            print(f"Context size: {len(result):,} chars")

    finally:

        await client.close()


if __name__ == "__main__":

    asyncio.run(main())
