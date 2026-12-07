
import argparse
import asyncio
import fcntl
import json
import os
import time

from datetime import datetime, timezone
from itertools import batched, islice
from pathlib import Path

from app.core.data_config import (
    DatasetSettings,
    ElasticsearchSettings,
)

from app.models.ingestion import RetrievalCollection

from app.repositories.legal_segments import (
    iter_legal_segments,
)

from app.ai_engineering.legal_rag.ingestion_policy import (
    evaluate_segment,
)

from app.ai_engineering.legal_rag.normalization import (
    normalize_segment,
)

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)

from app.infrastructure.elasticsearch.bulk_indexer import (
    bulk_index_documents,
)


SOURCE_BATCH_SIZE = 2000

PIPELINE_VERSION = 1


def dataset_identity(path: Path) -> dict:

    stat = path.stat()

    return {
        "path": str(path.resolve()),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def load_checkpoint(
    path: Path,
    identity: dict,
) -> dict:

    if not path.exists():

        return {
            "identity": identity,
            "processed_records": 0,
            "indexed_records": 0,
        }

    checkpoint = json.loads(
        path.read_text(encoding="utf-8")
    )

    if checkpoint["identity"] != identity:

        raise RuntimeError(
            "Checkpoint identity mismatch. "
            "Dataset, pipeline or index has changed."
        )

    return checkpoint


def save_checkpoint(
    path: Path,
    checkpoint: dict,
) -> None:

    temporary_path = path.with_suffix(".tmp")

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            checkpoint,
            file,
            ensure_ascii=False,
            indent=2,
        )

        file.flush()

        os.fsync(file.fileno())

    os.replace(
        temporary_path,
        path,
    )


def append_failure(
    path: Path,
    failure: dict,
) -> None:

    event = {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        **failure,
    }

    with path.open(
        "a",
        encoding="utf-8",
    ) as file:

        file.write(
            json.dumps(
                event,
                ensure_ascii=False,
                default=str,
            ) + "\n"
        )

        file.flush()

        os.fsync(file.fileno())


async def ingest_corpus(
    dataset_path: Path,
    batch_size: int,
    stop_after_legal: int | None = None,
) -> None:

    settings = ElasticsearchSettings()

    index_name = settings.ELASTICSEARCH_INDEX

    dataset_path = dataset_path.resolve(
        strict=True
    )

    state_dir = (
        dataset_path.parent
        / ".ingestion"
        / index_name
    )

    state_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    checkpoint_path = (
        state_dir / "checkpoint.json"
    )

    failure_path = (
        state_dir / "failures.jsonl"
    )

    lock_path = state_dir / "ingestion.lock"

    with lock_path.open("a") as lock:

        # Prevent concurrent ingestion processes
        # using the same checkpoint.
        fcntl.flock(
            lock,
            fcntl.LOCK_EX | fcntl.LOCK_NB,
        )

        client = create_elasticsearch_client()

        started_at = time.perf_counter()

        try:

            # Bind the checkpoint to the concrete
            # Elasticsearch index, not only its name.
            index_settings = (
                await client.indices.get_settings(
                    index=index_name,
                )
            )

            index_uuid = index_settings[
                index_name
            ]["settings"]["index"]["uuid"]

            identity = {
                "dataset": dataset_identity(
                    dataset_path
                ),
                "index_name": index_name,
                "index_uuid": index_uuid,
                "pipeline_version": PIPELINE_VERSION,
            }

            checkpoint = load_checkpoint(
                checkpoint_path,
                identity,
            )

            initial_indexed = checkpoint[
                "indexed_records"
            ]

            print("=" * 60)
            print("HARVEY SPECTRE — CORPUS INGESTION")
            print("=" * 60)

            print(f"Dataset: {dataset_path}")
            print(f"Index: {index_name}")
            print(f"Checkpoint: {checkpoint_path}")

            print(
                "Resuming from source record: "
                f"{checkpoint['processed_records']:,}"
            )

            print(
                "Previously indexed records: "
                f"{initial_indexed:,}"
            )

            segments = iter_legal_segments(
                dataset_path
            )

            remaining_segments = islice(
                segments,
                checkpoint["processed_records"],
                None,
            )

            reached_limit = (
                stop_after_legal is not None
                and initial_indexed >= stop_after_legal
            )

            try:

                if not reached_limit:

                    for batch in batched(
                        remaining_segments,
                        SOURCE_BATCH_SIZE,
                    ):

                        documents = []

                        for segment in batch:

                            decision = evaluate_segment(
                                segment
                            )

                            if (
                                decision.collection
                                != RetrievalCollection.LEGAL
                            ):
                                continue

                            document = normalize_segment(
                                segment,
                                decision,
                            )

                            documents.append(document)

                        def report_failure(failure: dict):

                            append_failure(
                                failure_path,
                                {
                                    "batch_start": checkpoint[
                                        "processed_records"
                                    ],
                                    **failure,
                                },
                            )

                        if documents:

                            result = (
                                await bulk_index_documents(
                                    client=client,
                                    index_name=index_name,
                                    documents=documents,
                                    batch_size=batch_size,
                                    on_failure=report_failure,
                                )
                            )

                            if (
                                result["failed"] > 0
                                or result["successful"]
                                != len(documents)
                            ):

                                raise RuntimeError(
                                    "Incomplete bulk batch. "
                                    "Checkpoint not advanced."
                                )

                        # Reject dataset changes during ingestion.
                        if (
                            dataset_identity(dataset_path)
                            != identity["dataset"]
                        ):

                            raise RuntimeError(
                                "Dataset changed during ingestion."
                            )

                        # Commit only after all writes succeed.
                        checkpoint["processed_records"] += len(
                            batch
                        )

                        checkpoint["indexed_records"] += len(
                            documents
                        )

                        save_checkpoint(
                            checkpoint_path,
                            checkpoint,
                        )

                        elapsed = (
                            time.perf_counter() - started_at
                        )

                        indexed_this_run = (
                            checkpoint["indexed_records"]
                            - initial_indexed
                        )

                        throughput = (
                            indexed_this_run / elapsed
                        )

                        print(
                            f"Scanned: "
                            f"{checkpoint['processed_records']:,} | "
                            f"Indexed: "
                            f"{checkpoint['indexed_records']:,} | "
                            f"Speed: {throughput:,.1f} docs/s",
                            flush=True,
                        )

                        if (
                            stop_after_legal is not None
                            and checkpoint["indexed_records"]
                            >= stop_after_legal
                        ):

                            reached_limit = True

                            break

            finally:

                segments.close()

            await client.indices.refresh(
                index=index_name,
            )

            count = await client.count(
                index=index_name,
                query={
                    "term": {
                        "collection": "legal",
                    }
                },
            )

            elapsed = (
                time.perf_counter() - started_at
            )

            print("\n--- INGESTION REPORT ---")

            print(
                f"Source records processed: "
                f"{checkpoint['processed_records']:,}"
            )

            print(
                f"Legal records acknowledged: "
                f"{checkpoint['indexed_records']:,}"
            )

            print(
                f"Elasticsearch legal documents: "
                f"{count['count']:,}"
            )

            print(f"Elapsed: {elapsed:.2f} seconds")

            if reached_limit:

                print(
                    "Status: PAUSED AT CHECKPOINT"
                )

            else:

                if (
                    count["count"]
                    != checkpoint["indexed_records"]
                ):

                    raise RuntimeError(
                        "Final count mismatch. "
                        "Check duplicate IDs or stale documents."
                    )

                print("Status: COMPLETED")

        except Exception as error:

            append_failure(
                failure_path,
                {
                    "type": "ingestion_error",
                    "error": str(error),
                },
            )

            raise

        finally:

            await client.close()


if __name__ == "__main__":

    dataset_settings = DatasetSettings()

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--dataset",
        type=Path,
        default=dataset_settings.LEGAL_DATASET_PATH,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=250,
    )

    parser.add_argument(
        "--stop-after-legal",
        type=int,
        default=None,
    )

    args = parser.parse_args()

    if args.batch_size <= 0:

        parser.error(
            "Batch size must be positive."
        )

    if (
        args.stop_after_legal is not None
        and args.stop_after_legal <= 0
    ):

        parser.error(
            "Stop limit must be positive."
        )

    asyncio.run(
        ingest_corpus(
            dataset_path=args.dataset,
            batch_size=args.batch_size,
            stop_after_legal=args.stop_after_legal,
        )
    )
