
from collections import Counter
from pathlib import Path

from app.ai_engineering.legal_rag.reader import iter_legal_segments


DATASET_PATH = Path(
    "/mnt/fedei/linux/project/dataset2/"
    "segments_fr_clean.jsonl"
)

OPTIONAL_FIELDS = [
    "title",
    "issuer",
    "instrument_type",
    "instrument_number",
    "article_label",
    "enacting_formula",
    "section",
    "tracking_id",
    "claim_number",
    "governorate",
]


def get_length_bucket(length: int) -> str:
    if length < 100:
        return "1-99"
    if length < 300:
        return "100-299"
    if length < 600:
        return "300-599"
    if length < 1000:
        return "600-999"
    if length < 2000:
        return "1000-1999"
    if length < 4000:
        return "2000-3999"
    return "4000-6000"


def main():
    total = 0

    corpora = Counter()
    kinds = Counter()
    source_languages = Counter()
    text_languages = Counter()
    years = Counter()
    corpus_kinds = Counter()
    review_flags = Counter()
    missing_fields = Counter()
    text_lengths = Counter()

    source_files = set()

    records_with_flags = 0
    total_text_length = 0
    min_text_length = float("inf")
    max_text_length = 0

    invalid_page_ranges = 0
    empty_source_line_ranges = 0

    print("Starting full dataset audit...\n")

    for segment in iter_legal_segments(DATASET_PATH):

        total += 1

        # Distribution
        corpora[segment.corpus] += 1
        kinds[segment.kind] += 1
        source_languages[segment.lang] += 1
        text_languages[segment.text_lang] += 1
        years[segment.year] += 1

        corpus_kinds[(segment.corpus, segment.kind)] += 1

        # Source coverage
        source_files.add(segment.source_path)

        # Review flags
        if segment.review_flags:
            records_with_flags += 1
            review_flags.update(segment.review_flags)

        # Optional metadata completeness
        for field in OPTIONAL_FIELDS:
            value = getattr(segment, field)

            if value is None or (
                isinstance(value, str) and not value.strip()
            ):
                missing_fields[field] += 1

        # Text statistics
        text_length = len(segment.text)

        total_text_length += text_length
        min_text_length = min(min_text_length, text_length)
        max_text_length = max(max_text_length, text_length)

        text_lengths[get_length_bucket(text_length)] += 1

        # Structural checks
        if len(segment.page_range) != 2:
            invalid_page_ranges += 1
        elif segment.page_range[1] < segment.page_range[0]:
            invalid_page_ranges += 1

        if not segment.source_line_ranges:
            empty_source_line_ranges += 1

        # Progress indicator
        if total % 100_000 == 0:
            print(f"Processed {total:,} records...", flush=True)

    # Final report
    print("\n" + "=" * 55)
    print("FULL LEGAL DATASET AUDIT")
    print("=" * 55)

    print(f"\nTotal validated records: {total:,}")
    print(f"Unique source files: {len(source_files):,}")

    print("\n--- CORPUS DISTRIBUTION ---")
    for name, count in sorted(corpora.items()):
        print(f"{name}: {count:,} ({count / total * 100:.2f}%)")

    print("\n--- SEGMENT KINDS ---")
    for name, count in sorted(kinds.items()):
        print(f"{name}: {count:,} ({count / total * 100:.2f}%)")

    print("\n--- CORPUS / KIND COMBINATIONS ---")
    for (corpus, kind), count in sorted(corpus_kinds.items()):
        print(f"{corpus} / {kind}: {count:,}")

    print("\n--- SOURCE LANGUAGES ---")
    for name, count in sorted(source_languages.items()):
        print(f"{name}: {count:,}")

    print("\n--- TEXT LANGUAGES ---")
    for name, count in sorted(text_languages.items()):
        print(f"{name}: {count:,}")

    print("\n--- YEAR COVERAGE ---")
    if years:
        print(f"Oldest year: {min(years)}")
        print(f"Newest year: {max(years)}")
        print("Most represented years:", years.most_common(10))

    print("\n--- OPTIONAL METADATA MISSING ---")
    for field in OPTIONAL_FIELDS:
        count = missing_fields[field]
        percentage = count / total * 100 if total else 0
        print(f"{field}: {count:,} ({percentage:.2f}%)")

    print("\n--- REVIEW FLAGS ---")
    print(f"Records with at least one flag: {records_with_flags:,}")
    for flag, count in review_flags.most_common():
        print(f"{flag}: {count:,}")

    print("\n--- TEXT LENGTH ---")
    if total:
        print(f"Minimum: {min_text_length}")
        print(f"Maximum: {max_text_length}")
        print(f"Average: {total_text_length / total:.2f}")

    for bucket, count in text_lengths.items():
        print(f"{bucket}: {count:,}")

    print("\n--- STRUCTURAL CHECKS ---")
    print(f"Invalid page ranges: {invalid_page_ranges:,}")
    print(f"Empty source line ranges: {empty_source_line_ranges:,}")

    print("\n" + "=" * 55)
    print("AUDIT COMPLETED")
    print("=" * 55)


if __name__ == "__main__":
    main()
