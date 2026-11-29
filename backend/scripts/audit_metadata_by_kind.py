
import re
from collections import Counter, defaultdict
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

ARABIC_PATTERN = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]"
)


def is_missing(value):
    return (
        value is None
        or (isinstance(value, str) and not value.strip())
    )


def main():
    totals = Counter()
    missing = defaultdict(Counter)
    flags = defaultdict(Counter)

    language_mismatches = 0
    arabic_text_records = 0

    mismatch_samples = []
    arabic_samples = []

    print("Starting metadata audit...\n")

    for segment in iter_legal_segments(DATASET_PATH):

        group = (segment.corpus, segment.kind)

        totals[group] += 1

        # Metadata completeness by corpus and kind
        for field in OPTIONAL_FIELDS:
            value = getattr(segment, field)

            if is_missing(value):
                missing[group][field] += 1

        # Review flags by corpus and kind
        flags[group].update(segment.review_flags)

        # Source language vs declared text language
        if segment.lang != segment.text_lang:
            language_mismatches += 1

            if len(mismatch_samples) < 10:
                mismatch_samples.append(segment)

        # Detect actual Arabic characters in extracted text
        if ARABIC_PATTERN.search(segment.text):
            arabic_text_records += 1

            if len(arabic_samples) < 10:
                arabic_samples.append(segment)

    print("=" * 65)
    print("METADATA COMPLETENESS BY CORPUS / KIND")
    print("=" * 65)

    for group in sorted(totals):
        corpus, kind = group
        total = totals[group]

        print(f"\n{corpus} / {kind}")
        print(f"Total records: {total:,}")

        for field in OPTIONAL_FIELDS:
            count = missing[group][field]
            percentage = count / total * 100

            print(
                f"  {field:<22} "
                f"missing: {count:>9,} "
                f"({percentage:6.2f}%)"
            )

    print("\n" + "=" * 65)
    print("REVIEW FLAGS BY CORPUS / KIND")
    print("=" * 65)

    for group in sorted(flags):
        print(f"\n{group[0]} / {group[1]}")

        for flag, count in flags[group].most_common():
            print(f"  {flag}: {count:,}")

    print("\n" + "=" * 65)
    print("LANGUAGE VALIDATION")
    print("=" * 65)

    print(
        "Source language != declared text language:",
        f"{language_mismatches:,}",
    )

    print(
        "Records containing Arabic Unicode characters:",
        f"{arabic_text_records:,}",
    )

    print("\nLanguage mismatch samples:")

    for segment in mismatch_samples:
        preview = segment.text[:120].replace("\n", " ")

        print(f"\nID: {segment.id}")
        print(f"Source language: {segment.lang}")
        print(f"Text language: {segment.text_lang}")
        print(f"Text preview: {preview}")

    print("\nArabic script samples:")

    for segment in arabic_samples:
        preview = segment.text[:120].replace("\n", " ")

        print(f"\nID: {segment.id}")
        print(f"Source language: {segment.lang}")
        print(f"Text language: {segment.text_lang}")
        print(f"Text preview: {preview}")

    print("\n" + "=" * 65)
    print("METADATA AUDIT COMPLETED")
    print("=" * 65)


if __name__ == "__main__":
    main()
