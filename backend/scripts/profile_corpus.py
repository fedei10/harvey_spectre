import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

# This profiler also supports invocation by file path from outside the backend.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.data_config import DatasetSettings


def profile_dataset(path: Path):

    total = 0
    invalid = 0

    corpora = Counter()
    kinds = Counter()
    languages = Counter()
    flags = Counter()

    field_counts = Counter()

    field_types = defaultdict(set)

    corpus_fields = defaultdict(Counter)

    samples = {}

    with path.open("r", encoding="utf-8") as file:

        for line_number, line in enumerate(
            file, start=1
        ):

            try:
                record = json.loads(line)

                if not isinstance(record, dict):
                    invalid += 1
                    continue

            except json.JSONDecodeError:

                invalid += 1
                continue

            total += 1

            corpus = str(record.get("corpus"))
            kind = str(record.get("kind"))

            corpora[corpus] += 1
            kinds[kind] += 1

            languages[
                str(record.get("text_lang"))
            ] += 1

            for key, value in record.items():

                field_counts[key] += 1

                field_types[key].add(
                    type(value).__name__
                )

                corpus_fields[corpus][key] += 1

            for flag in record.get("review_flags") or []:

                flags[str(flag)] += 1

            sample_key = f"{corpus}/{kind}"

            if sample_key not in samples:

                samples[sample_key] = record

            if total % 100000 == 0:

                print(f"Processed: {total:,}")

    return {
        "total_records": total,
        "invalid_records": invalid,
        "corpora": dict(corpora),
        "kinds": dict(kinds),
        "text_languages": dict(languages),
        "review_flags": dict(flags),
        "field_counts": dict(field_counts),
        "field_types": {
            key: sorted(value)
            for key, value in field_types.items()
        },
        "fields_by_corpus": {
            key: dict(value)
            for key, value in corpus_fields.items()
        },
        "samples": samples
    }


if __name__ == "__main__":

    report = profile_dataset(DatasetSettings().LEGAL_DATASET_PATH)

    with open(
        "full_corpus_profile.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\nProfiling completed.")
