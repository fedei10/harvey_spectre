"""Read review decisions and write a new, linked corpus. Never edit the source release."""
import csv
import orjson
from pathlib import Path


def read_reviews(path: Path | None) -> dict:
    selected = {}
    if path is None:
        return selected
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream, delimiter=";"):
            if not row["decision"].strip():
                continue
            key = row["review_id"]
            if key in selected:
                raise ValueError("Duplicate review decision")
            selected[key] = row
    return selected


def write_candidates(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("No changes found. Check the dataset.")
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "'" + v if v and v[0] in "=+-@" else v for k, v in row.items()})


def link_corpus(source: Path, output: Path, links: dict) -> None:
    pending = set(links)
    with source.open("rb", buffering=1024 * 1024) as inp, output.open("xb", buffering=1024 * 1024) as out:
        for line in inp:
            record = orjson.loads(line)
            key = record["id"]
            if "provision_links" in record:
                raise ValueError("Use a clean, unlinked input corpus")
            if key in links:
                pending.remove(key)
                record["provision_links"] = links[key]
                line = orjson.dumps(record, option=orjson.OPT_APPEND_NEWLINE)
            out.write(line)
        if pending:
            raise ValueError(f"{len(pending)} linked records missing from corpus")
