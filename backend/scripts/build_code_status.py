"""List every change to the main codes, for a jurist to check. Changes nothing in search.

    PYTHONPATH=. venv/bin/python scripts/build_code_status.py --dataset ../dataset2/segments_fr_clean.v6.jsonl --out ../dataset2/code_status

Writes changes.csv (one row per change, with the sentence it was read from),
a_verifier.csv (changes whose reach the rules cannot tell) and status.jsonl
(every article of each code with its status and history).
"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from app.ai_engineering.legal_rag.code_status import CODES, article_status, canonical, read_changes, unread_change
from app.schemas.legal_segment import LegalSegment
from app.ai_engineering.legal_rag.provisions import build_links, link_originals
from app.repositories.provision_links import link_corpus, read_reviews, write_candidates

LABELS = {"repealed": "abrogé", "replaced": "remplacé", "amended": "modifié en partie", "added": "ajouté",
          "suspended": "suspendu", "unknown": "statut non vérifié"}
# The French folder holds the Arabic edition of this issue, so the French rules cannot read it.
ARABIC_ONLY = [[
    "Loi n° 2016-36 du 29 avril 2016, relative aux procédures collectives (texte arabe seulement)",
    "Remplace le livre IV du code de commerce ; remplace l'alinéa 2 de l'article 11 et les articles 12, 225, 732 et 738",
    "journal-officiel/fr/2016/038.md", "",
]]
NAMED = re.compile("|".join(CODES.values()), re.I)


def base_code(record: dict) -> str | None:
    """The code's original publication: Code de commerce 1959, travail 1966, sociétés commerciales 2000."""
    title = (record["title"] or "").casefold()
    if record["year"] == 1959 and title.startswith("code de commerce") and "maritime" not in title:
        return "commerce"
    if record["year"] == 1966 and ("66-27" in title or title.startswith("code du travail")):
        return "travail"
    return "societes_commerciales" if record["instrument_number"] == "2000-93" else None


def load(dataset: Path) -> tuple[dict, dict]:
    """One pass: the records of an act follow each other, so only one act is held at a time."""
    bases, acts = defaultdict(dict), {}

    def keep(parent: str, lines: list[str]) -> None:
        if not any("code d" in line.lower() for line in lines):
            return
        records = [record for record in map(json.loads, lines) if record["kind"] == "article"]
        if records and (code := base_code(records[0])):
            bases[code][parent] = records
        elif any(NAMED.search(record["text"]) for record in records):
            acts[parent] = records

    current, held = None, []
    with dataset.open(encoding="utf-8") as handle:
        for line in handle:
            if '"corpus": "journal-officiel"' not in line[:600]:
                continue
            parent = line.split('"parent_id": "', 1)[1].split('"', 1)[0]
            if parent != current:
                keep(current, held)
                current, held = parent, []
            held.append(line)
    keep(current, held)
    return bases, acts


def own_articles(records: list[dict]) -> list[dict]:
    """A promulgating law has its own articles 1, 2, 3… before the code restarts at 1."""
    starts = [i for i, r in enumerate(records) if r["part"] == 1 and canonical(r["article_label"] or "") == "1"]
    return records[starts[1]:] if len(starts) > 1 and starts[1] < 10 else records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--linked-dataset", type=Path, help="New output JSONL with provision evidence")
    parser.add_argument("--reviews", type=Path, help="Completed provision_review.csv from the same sources")
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        parser.error("Choose an empty output directory. Existing reviews must be preserved.")
    if args.linked_dataset and args.linked_dataset.exists():
        parser.error("The linked dataset must be new.")
    bases, acts = load(args.dataset)

    changes, unread, where = [], [], {}
    all_acts = [*acts.values(), *(r for parents in bases.values() for r in parents.values())]
    for records in all_acts:
        act_text = "\n".join(r["text"] for r in records)
        articles = defaultdict(list)
        for record in records:
            articles[record["id"].rsplit(":", 1)[0]].append(record)
        for parts in articles.values():
            segment, text = LegalSegment(**parts[0]), "\n".join(r["text"] for r in parts)
            where[segment.id] = f"{segment.source_path}:{parts[0]['source_line_ranges'][0]['start_line']}"
            found = read_changes(segment, text, act_text)
            changes += found
            if not found and (sentence := unread_change(segment, text)):
                unread.append((segment, sentence))

    links, sheet = build_links(changes, all_acts, read_reviews(args.reviews))
    originals = {code: defaultdict(list) for code in CODES}
    for code, parents in bases.items():
        for records in parents.values():
            for record in own_articles(records):
                if record["article_label"]:
                    originals[code][canonical(record["article_label"])].append(record["id"])
    link_originals(links, originals)
    args.out.mkdir(parents=True, exist_ok=True)
    write_candidates(args.out / "provision_review.csv", sheet)
    if args.linked_dataset:
        link_corpus(args.dataset, args.linked_dataset, links)
    summary = {}
    with (args.out / "status.jsonl").open("w", encoding="utf-8") as handle:
        tables = {}
        for code in CODES:
            old = originals[code]
            tables[code] = article_status(code, old, changes)
            for article, entry in tables[code].items():
                handle.write(json.dumps({**asdict(entry), "original_chunks": old.get(article, [])}, ensure_ascii=False, default=str) + "\n")
            summary[code] = {"articles_in_original": len(old), **Counter(LABELS[e.status] for e in tables[code].values())}
    # utf-8-sig and ";" open correctly in a French spreadsheet.
    with (args.out / "changes.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["code", "article", "changement", "date", "loi", "fiabilité", "phrase lue", "source",
                         "statut final de l'article", "validation (oui/non)", "commentaire"])
        for c in sorted(changes, key=lambda c: (c.code, int(re.match(r"\d+", c.article)[0]), c.article, str(c.when))):
            writer.writerow([c.code.replace("_", " "), f"art. {c.article}", LABELS[c.kind], c.when, c.law[:160],
                             "explicite" if c.certain else f"à vérifier : {c.note}", f"« {c.sentence} »", where[c.evidence],
                             LABELS[tables[c.code][c.article].status], "", ""])
    with (args.out / "a_verifier.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["loi", "phrase lue", "source", "articles concernés (à compléter)"])
        writer.writerows(ARABIC_ONLY)
        for segment, sentence in sorted(unread, key=lambda u: u[0].year):
            writer.writerow([(segment.title or "")[:160], f"« {sentence} »", where[segment.id], ""])
    print(json.dumps({"changes": len(changes), "explicit": sum(c.certain for c in changes), "to_review": len(unread), "codes": summary},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
