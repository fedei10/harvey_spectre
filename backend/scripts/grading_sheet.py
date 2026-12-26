"""A CSV that a lawyer can grade in a spreadsheet, and its import into qrels.

  make    pool the top results of one or more indexes, unlabelled and shuffled
  import  read the filled `note` column (0 irrelevant, 1 partial, 2 answers it)

    PYTHONPATH=. venv/bin/python scripts/grading_sheet.py make evaluation/retrieval/real/questions.jsonl \\
        --index tunisian_legal --index tunisian_legal_chunks_v1 --out evaluation/retrieval/real/grading.csv
    PYTHONPATH=. venv/bin/python scripts/grading_sheet.py import evaluation/retrieval/real/grading.csv \\
        --qrels evaluation/retrieval/real/qrels.jsonl
"""
import argparse
import asyncio
import csv
import json
import random
from pathlib import Path

from app.schemas.retrieval_evaluation import RelevanceJudgment

COLUMNS = ["note", "question_id", "question", "loi", "article", "annee", "texte", "chunk_id"]


async def make(questions_path: Path, indexes: list[str], out: Path, depth: int) -> dict:
    from app.ai_engineering.legal_rag.evaluation.evaluator import load_questions
    from app.ai_engineering.legal_rag.retrieval import LexicalLegalRetriever
    from app.infrastructure.elasticsearch.client import create_elasticsearch_client

    if out.exists():
        raise SystemExit(f"{out} exists and may hold grades; choose another name.")
    client = create_elasticsearch_client()
    rows = []
    try:
        for question in load_questions(questions_path):
            pool = {}
            for index in indexes:
                retriever = LexicalLegalRetriever(client, index)
                for query in (question.query, *question.discovery_queries):
                    for hit in await retriever.search(query, depth):
                        # The first index listed supplies the title shown to the grader.
                        pool.setdefault(hit.chunk_id, hit)
            hits = list(pool.values())
            random.Random(question.id).shuffle(hits)  # the grader must not see the ranking
            rows += [["", question.id, question.query, h.title or "", h.article_number or "",
                      h.publication_year, h.original_text[:1500], h.chunk_id] for h in hits]
    finally:
        await client.close()
    with out.open("w", encoding="utf-8-sig", newline="") as handle:  # BOM: Excel reads the accents
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        # A cell starting with one of these would run as a formula.
        writer.writerows([[f"'{c}" if isinstance(c, str) and c[:1] in "=+-@" and c else c for c in row] for row in rows])
    return {"rows_to_grade": len(rows)}


def import_grades(sheet: Path, qrels: Path) -> dict:
    judgments, blank = {}, 0
    with sheet.open(encoding="utf-8-sig", newline="") as handle:
        sample = handle.readline()
        handle.seek(0)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","  # French spreadsheets save ";"
        for number, row in enumerate(csv.DictReader(handle, delimiter=delimiter), start=2):
            note = (row["note"] or "").strip()
            if not note:
                blank += 1
                continue
            if note not in {"0", "1", "2"}:
                raise SystemExit(f"Record {number}: note must be 0, 1, 2 or empty, not {note!r}. Nothing imported.")
            key = (row["question_id"], row["chunk_id"])
            judgments[key] = RelevanceJudgment(query_id=key[0], chunk_id=key[1], relevance=int(note))
    if not judgments:
        raise SystemExit("No grades in this sheet. Nothing imported.")
    qrels.write_text("".join(j.model_dump_json() + "\n" for j in judgments.values()), encoding="utf-8")
    return {"graded": len(judgments), "left_blank": blank}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("make")
    p.add_argument("questions", type=Path)
    p.add_argument("--index", action="append", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--depth", type=int, default=5)
    p = commands.add_parser("import")
    p.add_argument("sheet", type=Path)
    p.add_argument("--qrels", type=Path, required=True)
    args = parser.parse_args()
    result = (asyncio.run(make(args.questions, args.index, args.out, args.depth)) if args.command == "make"
              else import_grades(args.sheet, args.qrels))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
