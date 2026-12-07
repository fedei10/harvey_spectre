
import json

from pathlib import Path
from collections import Counter

from app.schemas.retrieval_evaluation import (
    RelevanceJudgment,
)


INPUT_PATH = Path(
    "evaluation/retrieval/candidates_labelled.json"
)

OUTPUT_PATH = Path(
    "evaluation/retrieval/qrels.jsonl"
)


def build_qrels(
    input_path: Path,
    output_path: Path,
) -> None:

    with input_path.open("r", encoding="utf-8") as file:
        report = json.load(file)

    judgments: list[RelevanceJudgment] = []

    seen_pairs: set[tuple[str, str]] = set()

    distribution = Counter()

    for question in report["questions"]:

        query_id = question["id"]

        relevant_count = 0

        for candidate in question["candidates"]:

            judgment = RelevanceJudgment(
                query_id=query_id,
                chunk_id=candidate["chunk_id"],
                relevance=candidate["relevance"],
            )

            pair = (
                judgment.query_id,
                judgment.chunk_id,
            )

            if pair in seen_pairs:
                raise ValueError(
                    f"Duplicate judgment: {pair}"
                )

            seen_pairs.add(pair)

            judgments.append(judgment)

            distribution[judgment.relevance] += 1

            if judgment.relevance > 0:
                relevant_count += 1

        print(
            f"{query_id}: "
            f"{relevant_count} relevant documents"
        )

        if relevant_count == 0:
            print(
                f"  WARNING: {query_id} has no "
                "known relevant documents."
            )

    if not judgments:
        raise ValueError("No judgments found.")

    with output_path.open(
        "x",
        encoding="utf-8",
    ) as file:

        for judgment in judgments:

            file.write(
                judgment.model_dump_json() + "\n"
            )

    print("\n--- QRELS REPORT ---")

    print(f"Total judgments: {len(judgments)}")

    for grade in range(3):
        print(
            f"Grade {grade}: {distribution[grade]}"
        )

    print(f"Output: {output_path}")


if __name__ == "__main__":

    build_qrels(
        input_path=INPUT_PATH,
        output_path=OUTPUT_PATH,
    )
