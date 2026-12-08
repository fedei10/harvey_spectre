"""Corpus quality audit (roadmap D01–D05, D09–D14) in one streaming pass.

Writes, under --out:

  report.json       counts per issue, severity, class, corpus/lang/kind/decade
  issues.jsonl      one line per segment with at least one issue
  duplicates.jsonl  exact and near duplicates (MinHash)
  sample.jsonl      stratified sample with empty `verified` fields (D02)
  alignments.jsonl  French–Arabic act pairs (D14)

    PYTHONPATH=. venv/bin/python scripts/audit_corpus.py --limit 50000 --out ../dataset2/audit
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from app.core.data_config import DatasetSettings
from app.repositories.legal_segments import iter_legal_segments
from app.ai_engineering.legal_rag.corpus.alignment import Aligner, act_key
from app.ai_engineering.legal_rag.corpus.audit import ArticleSequence, Issue, audit_segment
from app.ai_engineering.legal_rag.corpus.boilerplate import strip_page_furniture
from app.ai_engineering.legal_rag.corpus.classification import classify
from app.ai_engineering.legal_rag.corpus.dedup import DuplicateIndex
from app.ai_engineering.legal_rag.corpus.sampling import StratifiedSampler


def run(dataset: Path, out: Path, limit: int | None, per_stratum: int, every: int = 1) -> dict:
    out.mkdir(parents=True, exist_ok=True)

    totals = Counter()
    by_issue, by_class = Counter(), Counter()
    by_cell: dict = defaultdict(Counter)
    examples: dict = defaultdict(list)
    sequence, duplicates, sampler, aligner = ArticleSequence(), DuplicateIndex(), StratifiedSampler(per_stratum), Aligner()
    previous_parent = None

    def record(segment_id: str, issues: list[Issue], handle) -> None:
        for issue in issues:
            by_issue[(issue.code, issue.severity)] += 1
            if len(examples[issue.code]) < 10:
                examples[issue.code].append(segment_id)
        handle.write(json.dumps({
            "id": segment_id,
            "issues": [issue.__dict__ for issue in issues],
        }, ensure_ascii=False) + "\n")

    with (out / "issues.jsonl").open("w", encoding="utf-8") as issues_file, \
         (out / "duplicates.jsonl").open("w", encoding="utf-8") as dup_file:
        for position, segment in enumerate(iter_legal_segments(dataset, limit)):
            if position % every:
                continue
            if previous_parent and segment.parent_id != previous_parent:
                if parent_issues := sequence.flush(previous_parent):
                    record(previous_parent, parent_issues, issues_file)
            previous_parent = segment.parent_id

            audit = audit_segment(segment)
            _, stripped = strip_page_furniture(segment.text)
            if stripped:
                audit.issues.append(Issue("page_furniture", "info", str(stripped)))
            label = classify(segment, audit.signals)
            if every == 1:  # gaps are meaningless when records are skipped
                sequence.add(segment)
            for kind, other, score in duplicates.add(segment.id, segment.text):
                audit.issues.append(Issue(f"{kind}_duplicate", "info", other))
                dup_file.write(json.dumps({"id": segment.id, "of": other, "kind": kind, "similarity": score}) + "\n")
            if key := act_key(segment):
                aligner.add(key)

            totals["segments"] += 1
            totals[audit.worst or "clean"] += 1
            by_class[label.label] += 1
            by_cell[f"{segment.corpus}|{segment.lang}|{segment.kind}|{segment.year // 10 * 10}s"][audit.worst or "clean"] += 1
            if audit.issues:
                record(segment.id, audit.issues, issues_file)
            sampler.offer(
                sampler.stratum(segment.corpus, segment.lang, segment.kind, audit.worst, segment.year),
                {
                    "id": segment.id,
                    "predicted_class": label.label,
                    "class_evidence": label.evidence,
                    "ocr_score": audit.ocr_score,
                    "issues": [i.code for i in audit.issues],
                    "title": segment.title,
                    "text": segment.text[:1500],
                },
            )
        if previous_parent and (parent_issues := sequence.flush(previous_parent)):
            record(previous_parent, parent_issues, issues_file)

    with (out / "sample.jsonl").open("w", encoding="utf-8") as handle:
        for row in sampler.records():
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    alignments = aligner.alignments()
    with (out / "alignments.jsonl").open("w", encoding="utf-8") as handle:
        for pair in alignments:
            handle.write(json.dumps(pair.__dict__) + "\n")

    report = {
        "dataset": str(dataset),
        "limit": limit,
        "totals": dict(totals),
        "issues": {f"{code}:{severity}": n for (code, severity), n in by_issue.most_common()},
        "document_classes": dict(by_class.most_common()),
        "cells": {cell: dict(counts) for cell, counts in sorted(by_cell.items())},
        "examples": examples,
        "alignments": Counter(a.method for a in alignments),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DatasetSettings().LEGAL_DATASET_PATH)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--per-stratum", type=int, default=20)
    parser.add_argument("--every", type=int, default=1, help="audit one record in N (a quick spread-out sample)")
    args = parser.parse_args()
    report = run(args.dataset, args.out, args.limit, args.per_stratum, args.every)
    print(json.dumps({k: report[k] for k in ("totals", "document_classes")}, indent=2))
    print("top issues:", json.dumps(dict(list(report["issues"].items())[:15]), indent=2, ensure_ascii=False))
