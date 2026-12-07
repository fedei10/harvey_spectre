
import argparse
import asyncio
import json

from pathlib import Path

from app.core.data_config import ElasticsearchSettings

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)

from app.infrastructure.elasticsearch.search import (
    build_bm25_query,
)

from app.ai_engineering.legal_rag.evaluation.evaluator import (
    load_qrels,
)


def print_term_contributions(
    explanation: dict,
) -> None:

    description = explanation.get("description", "")

    if description.startswith("weight("):

        print(
            f"    {explanation['value']:.4f} "
            f"| {description}"
        )

    for child in explanation.get("details", []):

        print_term_contributions(child)


async def diagnose(
    report_path: Path,
    query_id: str,
) -> None:

    report = json.loads(
        report_path.read_text(encoding="utf-8")
    )

    result = next(
        (
            item for item in report["results"]
            if item["query_id"] == query_id
        ),
        None,
    )

    if result is None:
        raise ValueError(f"Unknown query: {query_id}")

    qrels = load_qrels(
        Path("evaluation/retrieval/qrels.jsonl")
    )

    judgments = qrels[query_id]

    query = result["query"]

    query_body = build_bm25_query(query)

    settings = ElasticsearchSettings()

    index_name = settings.ELASTICSEARCH_INDEX

    client = create_elasticsearch_client()

    try:

        print(f"\nQuestion: {query}")

        print("\n--- ACTUAL BM25 QUERY ---")

        print(
            json.dumps(
                query_body,
                ensure_ascii=False,
                indent=2,
            )
        )

        print("\n--- ANALYZED TOKENS ---")

        for field in ("title", "content", "title.phrase"):

            analysis = await client.indices.analyze(
                index=index_name,
                field=field,
                text=query,
            )

            tokens = [
                item["token"]
                for item in analysis["tokens"]
            ]

            print(f"{field}: {tokens}")

        selected = {}

        # Highest-ranked document
        if result["ranking"]:

            first = result["ranking"][0]

            selected[first["chunk_id"]] = "Rank 1"

        # Highest-graded known relevant document
        positives = [
            (chunk_id, grade)
            for chunk_id, grade in judgments.items()
            if grade > 0
        ]

        if positives:

            best_id, _ = max(
                positives,
                key=lambda item: item[1],
            )

            selected[best_id] = (
                selected.get(best_id, "")
                + " | Known relevant evidence"
            ).strip(" |")

        explanations = []

        for chunk_id, label in selected.items():

            response = await client.explain(
                index=index_name,
                id=chunk_id,
                query=query_body,
            )

            explanation = response.get(
                "explanation", {}
            )

            print(f"\n--- {label} ---")

            print(f"Chunk: {chunk_id}")

            print(
                f"Relevance: "
                f"{judgments.get(chunk_id)}"
            )

            print(f"Matched: {response['matched']}")

            print(
                f"Score: "
                f"{explanation.get('value', 0):.4f}"
            )

            print("Term contributions:")

            print_term_contributions(explanation)

            explanations.append({
                "chunk_id": chunk_id,
                "label": label,
                "response": dict(response),
            })

        output_path = report_path.parent / (
            f"{report_path.stem}_{query_id}_explain.json"
        )

        output_path.write_text(
            json.dumps(
                explanations,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        print(f"\nFull explanations: {output_path}")

    finally:

        await client.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--report",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--query-id",
        required=True,
    )

    args = parser.parse_args()

    asyncio.run(
        diagnose(
            report_path=args.report,
            query_id=args.query_id,
        )
    )
