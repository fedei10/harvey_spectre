
from collections import Counter
from pathlib import Path
from time import perf_counter

from app.repositories.legal_segments import (
    iter_legal_segments,
)

from app.ai_engineering.legal_rag.ingestion_policy import (
    evaluate_segment,
)

from app.models.ingestion import RetrievalCollection


DATASET_PATH = Path(
    "/mnt/fedei/linux/project/dataset2/"
    "segments_fr_clean.jsonl"
)


def main():

    start = perf_counter()

    collections = Counter()
    collection_kinds = Counter()
    review_reasons = Counter()
    accepted_warnings = Counter()

    total = 0

    for segment in iter_legal_segments(DATASET_PATH):

        decision = evaluate_segment(segment)

        collection = decision.collection.value

        total += 1

        collections[collection] += 1

        collection_kinds[
            (collection, segment.kind)
        ] += 1

        if decision.collection == RetrievalCollection.REVIEW:

            review_reasons.update(decision.reasons)

        else:

            accepted_warnings.update(decision.reasons)

        if total % 100_000 == 0:
            print(
                f"Processed {total:,} records",
                flush=True,
            )

    elapsed = perf_counter() - start

    print("\n" + "=" * 60)
    print("INGESTION POLICY REPORT")
    print("=" * 60)

    print(f"Total records: {total:,}")
    print(f"Execution time: {elapsed:.2f} seconds")

    if elapsed > 0:
        print(f"Throughput: {total / elapsed:,.0f} records/s")

    print("\n--- COLLECTION DISTRIBUTION ---")

    for collection, count in collections.most_common():

        percentage = count / total * 100

        print(
            f"{collection}: "
            f"{count:,} ({percentage:.2f}%)"
        )

    print("\n--- COLLECTION / KIND ---")

    for (collection, kind), count in sorted(
        collection_kinds.items()
    ):
        print(f"{collection} / {kind}: {count:,}")

    print("\n--- REVIEW REASONS ---")

    for reason, count in review_reasons.most_common():
        print(f"{reason}: {count:,}")

    print("\n--- ACCEPTED RECORD WARNINGS ---")

    for reason, count in accepted_warnings.most_common():
        print(f"{reason}: {count:,}")

    assert sum(collections.values()) == total

    print("\nAll records classified successfully.")


if __name__ == "__main__":
    main()
