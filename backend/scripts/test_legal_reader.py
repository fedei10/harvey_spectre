from collections import Counter

from app.core.data_config import DatasetSettings
from app.repositories.legal_segments import iter_legal_segments


def main():
    corpora = Counter()
    kinds = Counter()
    text_languages = Counter()

    count = 0

    for segment in iter_legal_segments(
        DatasetSettings().LEGAL_DATASET_PATH,
        limit=1000,
    ):
        count += 1

        corpora[segment.corpus] += 1
        kinds[segment.kind] += 1
        text_languages[segment.text_lang] += 1

        if count <= 3:
            print(f"\nRecord {count}")
            print("ID:", segment.id)
            print("Corpus:", segment.corpus)
            print("Kind:", segment.kind)
            print("Text length:", len(segment.text))

    print("\n========== READER REPORT ==========")
    print("Validated records:", count)
    print("Corpora:", dict(corpora))
    print("Kinds:", dict(kinds))
    print("Text languages:", dict(text_languages))


if __name__ == "__main__":
    main()
