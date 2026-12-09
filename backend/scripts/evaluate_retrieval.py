
import argparse
import asyncio
import hashlib
import json

from datetime import datetime, timezone
from pathlib import Path

from app.core.data_config import ElasticsearchSettings

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)
from app.ai_engineering.legal_rag.query_normalized_retriever import (
    QueryNormalizedRetriever,
)

from app.ai_engineering.legal_rag.query_normalization import (
    normalize_legal_query,
)

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
    LexicalLegalRetriever,
)

from app.ai_engineering.legal_rag.evaluation.statistics import bootstrap_interval

from app.ai_engineering.legal_rag.evaluation.evaluator import (
    load_questions,
    load_qrels,
    evaluate_retriever,
)


def file_hash(path: Path) -> str:

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def format_metric(value: float | None) -> str:

    return (
        f"{value:.4f}"
        if value is not None
        else "N/A"
    )


def print_report(report: dict) -> None:

    k = report["k"]

    print("\n--- PER-QUESTION RESULTS ---")

    for result in report["results"]:

        metrics = result["metrics"]

        print(
            f"\n[{result['query_id']}] "
            f"{result['query']}"
        )

        print(
            f"  Precision@{k}: "
            f"{format_metric(metrics['precision'])}"
        )

        print(
            f"  Recall@{k}: "
            f"{format_metric(metrics['recall'])}"
        )

        print(
            f"  RR@{k}: "
            f"{format_metric(metrics['reciprocal_rank'])}"
        )

        print(
            f"  nDCG@{k}: "
            f"{format_metric(metrics['ndcg'])}"
        )

        print(
            f"  Coverage: "
            f"{format_metric(metrics['judgment_coverage'])}"
        )

        print(
            f"  Latency: "
            f"{result['latency_ms']:.2f} ms"
        )

    aggregate = report["aggregate"]

    print("\n--- AGGREGATE RESULTS ---")

    names = {
        "precision": f"Precision@{k}",
        "recall": f"Recall@{k}",
        "hit": f"Hit Rate@{k}",
        "reciprocal_rank": f"MRR@{k}",
        "ndcg": f"nDCG@{k}",
        "judgment_coverage": "Judgment coverage",
    }

    for key, label in names.items():

        count = aggregate[f"{key}_query_count"]

        print(
            f"{label:<22}: "
            f"{format_metric(aggregate[key])} "
            f"({count} queries)"
        )

    print("\n--- LATENCY ---")

    for name, value in aggregate["latency_ms"].items():

        print(f"{name.upper():<8}: {value:.2f} ms")

    print(
        "\nQuestions without known positives: "
        f"{aggregate['questions_without_known_positives']}"
    )

    interval = bootstrap_interval([
        r["metrics"]["ndcg"] for r in report["results"]
        if r["answerable"] and r["metrics"]["ndcg"] is not None
    ] or [0.0])
    print(f"nDCG@{k} 95% CI      : [{interval.low:.4f}, {interval.high:.4f}]")
    print(f"Act-level nDCG@{k}   : {format_metric(report['aggregate_parent']['ndcg'])}")
    for language, values in report["by_language"].items():
        print(f"nDCG@{k} ({language})        : {format_metric(values['ndcg'])} ({values['question_count']} questions)")


async def run_evaluation(
    questions_path: Path,
    qrels_path: Path,
    output_dir: Path,
    k: int,
    variant: str = "baseline",
    split: str | None = None,
    warmup: int = 0,
) -> None:

    questions = load_questions(questions_path)
    qrels = load_qrels(qrels_path)

    if split:
        # Questions without a split predate E05 and count as dev.
        questions = [q for q in questions if (q.split or "dev") == split]
        qrels = {q.id: qrels[q.id] for q in questions if q.id in qrels}

    settings = ElasticsearchSettings()

    index_name = settings.ELASTICSEARCH_INDEX

    client = create_elasticsearch_client()

    try:

        index_info = await client.indices.get(
            index=index_name
        )

        index_uuid = index_info[index_name][
            "settings"
        ]["index"]["uuid"]

        count_response = await client.count(
            index=index_name,
            query={
                "term": {
                    "collection": "legal"
                }
            },
        )

        base_retriever = BM25LegalRetriever(
            client=client,
            index_name=index_name,
        )

        if variant == "normalized":
            retriever = QueryNormalizedRetriever(base_retriever)
            experiment_name = "bm25_normalized"
        elif variant == "lexical":
            retriever = LexicalLegalRetriever(client, index_name)
            experiment_name = "lexical_v2"
        else:
            retriever = base_retriever
            experiment_name = "bm25_baseline"

        print("--- RETRIEVAL EXPERIMENT ---")

        print(f"Retriever: {experiment_name}")
        print(f"Index: {index_name}")
        print(f"Documents: {count_response['count']}")
        print(f"Questions: {len(questions)}")
        print(f"Top K: {k}")

        report = await evaluate_retriever(
            retriever=retriever,
            questions=questions,
            qrels=qrels,
            k=k,
            warmup=warmup,
        )

        now = datetime.now(timezone.utc)

        report["experiment"] = {
            "retriever": experiment_name,
            "created_at": now.isoformat(),
            "index": index_name,
            "index_uuid": index_uuid,
            "legal_document_count": count_response["count"],
            "questions_sha256": file_hash(
                questions_path
            ),
            "qrels_sha256": file_hash(
                qrels_path
            ),
            "execution_mode": "sequential",
            "warmup_requests": warmup,
            "split": split,
        }

        output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        timestamp = now.strftime(
            "%Y%m%dT%H%M%S_%fZ"
        )

        output_path = (
            output_dir
            / f"{experiment_name}_k{k}_{timestamp}.json"
        )

        with output_path.open(
            "x",
            encoding="utf-8",
        ) as file:

            json.dump(
                report,
                file,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )

        print_report(report)

        print(f"\nReport saved: {output_path}")
        for result in report["results"]:
         result["effective_query"] = (
        normalize_legal_query(result["query"])
        if variant == "normalized"
        else result["query"]
    )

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
        "--qrels",
        type=Path,
        default=Path(
            "evaluation/retrieval/qrels.jsonl"
        ),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(
            "evaluation/retrieval/runs"
        ),
    )

    parser.add_argument(
        "--k",
        type=int,
        default=5,
    )
    parser.add_argument(
    "--variant",
    choices=["baseline", "normalized", "lexical"],
    default="baseline",
    help="Retrieval experiment variant.",
)

    parser.add_argument("--split", choices=["dev", "test"], help="evaluate one split only (E05)")
    parser.add_argument("--warmup", type=int, default=0, help="untimed warm-up queries (E13)")

    args = parser.parse_args()

    if not 1 <= args.k <= 50:

        parser.error(
            "k must be between 1 and 50."
        )

    asyncio.run(
        run_evaluation(
            questions_path=args.questions,
            qrels_path=args.qrels,
            output_dir=args.output_dir,
            k=args.k,
            variant=args.variant,
            split=args.split,
            warmup=args.warmup,
        )
    )
