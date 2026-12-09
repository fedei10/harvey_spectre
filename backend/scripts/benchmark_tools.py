"""Benchmark maintenance (E01–E07, E10–E12, E14). Offline: no Elasticsearch.

  known-items   sample articles and write exact-reference questions + qrels
  split         add a stable dev/test split to a questions file
  annotate      grade, in the terminal, the unjudged chunks a run retrieved
  remap         carry qrels across a dataset release by content hash
  compare       paired comparison of two runs; exit 1 on a significant regression

    PYTHONPATH=. venv/bin/python scripts/benchmark_tools.py known-items --count 300 --out evaluation/retrieval/known_items
    PYTHONPATH=. venv/bin/python scripts/benchmark_tools.py annotate evaluation/retrieval/runs/<run>.json
    PYTHONPATH=. venv/bin/python scripts/benchmark_tools.py compare runs/a.json runs/b.json --fail-on-regression 0.02
"""
import argparse
import json
import random
import sys
from pathlib import Path

from app.core.data_config import DatasetSettings
from app.repositories.legal_segments import iter_legal_segments
from app.schemas.retrieval_evaluation import RelevanceJudgment
from app.ai_engineering.legal_rag.corpus.release import read_chunk_hashes
from app.ai_engineering.legal_rag.evaluation.benchmark import (
    assign_split, known_item_question, remap_qrels, unjudged,
)
from app.ai_engineering.legal_rag.evaluation.evaluator import load_qrels, load_questions
from app.ai_engineering.legal_rag.evaluation.statistics import compare_reports, regressions

DEFAULT_QRELS = Path("evaluation/retrieval/qrels_v2.jsonl")


def write_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write((row.model_dump_json() if hasattr(row, "model_dump_json") else json.dumps(row, ensure_ascii=False)) + "\n")


def known_items(dataset: Path, out: Path, count: int, seed: int) -> dict:
    """Reservoir-sample per (language, decade) so old and recent law both appear."""
    rng = random.Random(seed)
    strata: dict[tuple, list] = {}
    seen: dict[tuple, int] = {}
    for segment in iter_legal_segments(dataset):
        question = known_item_question(segment, rng)
        if question is None:
            continue
        key = (question.language, segment.year // 10)
        seen[key] = seen.get(key, 0) + 1
        bucket = strata.setdefault(key, [])
        if len(bucket) < count:
            bucket.append(question)
        elif (slot := rng.randrange(seen[key])) < count:
            bucket[slot] = question
    # Round-robin across strata up to `count`.
    chosen, by_key = [], {k: list(v) for k, v in strata.items()}
    while len(chosen) < count and any(by_key.values()):
        for key in sorted(by_key):
            if by_key[key] and len(chosen) < count:
                chosen.append(by_key[key].pop())
    write_jsonl(out / "questions.jsonl", chosen)
    write_jsonl(out / "qrels.jsonl", [
        RelevanceJudgment(query_id=q.id, chunk_id=q.expected_evidence, relevance=2) for q in chosen
    ])
    return {"questions": len(chosen), "strata": {f"{k[0]}|{k[1]}0s": n for k, n in sorted(seen.items())}}


def split(path: Path, test_share: float) -> dict:
    questions = load_questions(path)
    for question in questions:
        question.split = question.split or assign_split(question.id, test_share)
    write_jsonl(path, questions)
    return {s: sum(q.split == s for q in questions) for s in ("dev", "test")}


def annotate(run_path: Path, qrels_path: Path, dataset: Path, depth: int) -> dict:
    run = json.loads(run_path.read_text())
    qrels = load_qrels(qrels_path) if qrels_path.exists() else {}
    todo = [
        (result["query_id"], result["query"], chunk)
        for result in run["results"]
        for chunk in unjudged([r["chunk_id"] for r in result["ranking"]], qrels.get(result["query_id"], {}), depth)
    ]
    if not todo:
        return {"unjudged": 0}
    wanted = {chunk for _, _, chunk in todo}
    texts = {}
    for segment in iter_legal_segments(dataset):
        if segment.id in wanted:
            texts[segment.id] = (segment.title or "", segment.text)
            if len(texts) == len(wanted):
                break
    added = 0
    with qrels_path.open("a", encoding="utf-8") as handle:
        for query_id, query, chunk in todo:
            title, text = texts.get(chunk, ("", "<not in this dataset>"))
            print(f"\n[{query_id}] {query}\n  {chunk}\n  {title}\n  {text[:1200]}")
            answer = input("grade 0 (irrelevant) / 1 (partial) / 2 (answers it) / s skip / q quit: ").strip()
            if answer == "q":
                break
            if answer not in ("0", "1", "2"):
                continue
            handle.write(RelevanceJudgment(query_id=query_id, chunk_id=chunk, relevance=int(answer)).model_dump_json() + "\n")
            added += 1
    return {"unjudged": len(todo), "graded": added}


def remap(qrels_path: Path, releases: Path, old: str, new: str, out: Path) -> dict:
    remapped, lost = remap_qrels(
        load_qrels(qrels_path),
        read_chunk_hashes(releases / old / "chunks.tsv"),
        read_chunk_hashes(releases / new / "chunks.tsv"),
    )
    write_jsonl(out, [
        RelevanceJudgment(query_id=q, chunk_id=c, relevance=g)
        for q, judgments in remapped.items() for c, g in judgments.items()
    ])
    write_jsonl(out.with_suffix(".lost.jsonl"), [{"query_id": q, "chunk_id": c} for q, c in lost])
    return {"kept": sum(map(len, remapped.values())), "needs_rejudging": len(lost)}


def compare(baseline: Path, candidate: Path, tolerance: float | None) -> int:
    results = compare_reports(json.loads(baseline.read_text()), json.loads(candidate.read_text()))
    print(f"{'metric':<16}{'base':>8}{'cand':>8}{'delta':>8}  95% CI of delta      p")
    for c in results:
        mark = "*" if c.significant else " "
        print(f"{c.metric:<16}{c.baseline:>8.4f}{c.candidate:>8.4f}{c.delta:>+8.4f}  "
              f"[{c.delta_interval.low:+.4f}, {c.delta_interval.high:+.4f}]  {c.p_value:.3f}{mark}  (n={c.questions})")
    if tolerance is not None and (bad := regressions(results, tolerance)):
        print("REGRESSION:", ", ".join(c.metric for c in bad))
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DatasetSettings().LEGAL_DATASET_PATH)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("known-items")
    p.add_argument("--count", type=int, default=300)
    p.add_argument("--seed", type=int, default=13)
    p.add_argument("--out", type=Path, default=Path("evaluation/retrieval/known_items"))
    p = commands.add_parser("split")
    p.add_argument("questions", type=Path)
    p.add_argument("--test-share", type=float, default=0.5)
    p = commands.add_parser("annotate")
    p.add_argument("run", type=Path)
    p.add_argument("--qrels", type=Path, default=DEFAULT_QRELS)
    p.add_argument("--depth", type=int, default=10)
    p = commands.add_parser("remap")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--qrels", type=Path, default=DEFAULT_QRELS)
    p.add_argument("--releases", type=Path, default=DatasetSettings().LEGAL_DATASET_PATH.parent / "releases")
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("compare")
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("--fail-on-regression", type=float, metavar="TOLERANCE")
    args = parser.parse_args()

    if args.command == "compare":
        sys.exit(compare(args.baseline, args.candidate, args.fail_on_regression))
    result = {
        "known-items": lambda: known_items(args.dataset, args.out, args.count, args.seed),
        "split": lambda: split(args.questions, args.test_share),
        "annotate": lambda: annotate(args.run, args.qrels, args.dataset, args.depth),
        "remap": lambda: remap(args.qrels, args.releases, args.old, args.new, args.out),
    }[args.command]()
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
