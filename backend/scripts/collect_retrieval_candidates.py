
import argparse
import asyncio
import json

from pathlib import Path
from datetime import datetime, timezone

from app.schemas.retrieval_evaluation import (
    EvaluationQuestion,
)

from app.core.data_config import (
    ElasticsearchSettings,
)

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
)


def load_questions(
    path: Path,
) -> list[EvaluationQuestion]:

    questions = []

    with path.open("r", encoding="utf-8") as file:

        for line in file:

            if not line.strip():
                continue

            question = (
                EvaluationQuestion.model_validate_json(
                    line
                )
            )

            questions.append(question)

    ids = [question.id for question in questions]

    if len(ids) != len(set(ids)):

        raise ValueError(
            "Duplicate evaluation question IDs."
        )

    return questions


async def collect_candidates(
    questions_path: Path,
    output_path: Path,
    top_k: int,
) -> None:

    questions = load_questions(questions_path)

    settings = ElasticsearchSettings()

    client = create_elasticsearch_client()

    try:

        retriever = BM25LegalRetriever(
            client=client,
            index_name=settings.ELASTICSEARCH_INDEX,
        )

        report = {
            "retriever": "bm25_baseline",
            "index": settings.ELASTICSEARCH_INDEX,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "pool_depth": top_k,
            "questions": [],
        }

        for question in questions:

            print(
                f"\n[{question.id}] {question.query}"
            )

            candidates = {}

            search_queries = list(
                dict.fromkeys([
                    question.query,
                    *question.discovery_queries,
                ])
            )

            for query in search_queries:

                hits = await retriever.search(
                    query=query,
                    top_k=top_k,
                )

                print(
                    f"  {len(hits)} results: {query}"
                )

                for rank, hit in enumerate(
                    hits,
                    start=1,
                ):

                    if hit.chunk_id not in candidates:

                        candidates[hit.chunk_id] = {
                            **hit.model_dump(
                                mode="json"
                            ),
                            "relevance": None,
                            "retrieved_by": [],
                        }

                    candidates[
                        hit.chunk_id
                    ]["retrieved_by"].append({
                        "query": query,
                        "rank": rank,
                        "score": hit.score,
                    })

            report["questions"].append({
                **question.model_dump(mode="json"),
                "candidate_count": len(candidates),
                "candidates": list(
                    candidates.values()
                ),
            })

            print(
                f"  Unique candidates: "
                f"{len(candidates)}"
            )

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # Exclusive creation prevents accidentally
        # overwriting manually labelled candidates.
        with output_path.open(
            "x",
            encoding="utf-8",
        ) as file:

            json.dump(
                report,
                file,
                ensure_ascii=False,
                indent=2,
            )

        total_candidates = sum(
            question["candidate_count"]
            for question in report["questions"]
        )

        print("\n--- CANDIDATE COLLECTION REPORT ---")

        print(f"Questions: {len(questions)}")

        print(
            f"Total candidates: {total_candidates}"
        )

        print(f"Output: {output_path}")

    finally:

        await client.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--questions",
        type=Path,
        default=Path(
            "evaluation/retrieval/questions.jsonl"
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "evaluation/retrieval/candidates.json"
        ),
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
    )

    args = parser.parse_args()

    if not 1 <= args.top_k <= 50:

        parser.error(
            "top-k must be between 1 and 50."
        )

    asyncio.run(
        collect_candidates(
            questions_path=args.questions,
            output_path=args.output,
            top_k=args.top_k,
        )
    )
