import argparse
import json

from pathlib import Path
from collections import Counter
from itertools import islice


def read_jsonl(path: Path):

    with path.open("r", encoding="utf-8") as file:

        for line_number, line in enumerate(
            file,
            start=1
        ):

            if not line.strip():
                continue

            try:

                record = json.loads(line)

            except json.JSONDecodeError as exc:

                print(
                    f"Invalid JSON at line "
                    f"{line_number}: {exc}"
                )

                continue

            if not isinstance(record, dict):
                print(f"Invalid record at line {line_number}")
                continue

            yield record


def main():
    parser = argparse.ArgumentParser(description="Profile the fields in a JSONL dataset.")
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--limit", type=int, help="Maximum number of valid records to inspect")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be nonnegative")
    if args.file.resolve() == args.output.resolve():
        parser.error("--output must be different from --file")

    records_inspected = 0
    field_counts = Counter()
    for record in islice(read_jsonl(args.file), args.limit):
        records_inspected += 1
        field_counts.update(record.keys())

    profile = {
        "source": str(args.file.resolve()),
        "records_inspected": records_inspected,
        "field_counts": dict(sorted(field_counts.items())),
    }
    args.output.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved profile of {records_inspected:,} records to {args.output.resolve()}")


if __name__ == "__main__":
    main()
