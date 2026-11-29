
import json

from pathlib import Path

from pydantic import ValidationError

from app.schemas.index import (
    LegalSegment
)


DATASET_PATH = Path(
    "/mnt/fedei/linux/project/dataset2/"
    "segments_fr_clean.jsonl"
)


def main():

    # Read one JSONL record
    with DATASET_PATH.open(
        "r",
        encoding="utf-8"
    ) as file:

        first_line = next(file)

    # Convert JSON directly into a Pydantic model
    segment = LegalSegment.model_validate_json(
        first_line
    )

    print("\nVALID RECORD")
    print("--------------------------")

    print("ID:", segment.id)
    print("Corpus:", segment.corpus)
    print("Kind:", segment.kind)
    print("Year:", segment.year)
    print("Text length:", len(segment.text))

    print("\nAdditional metadata:")
    print(segment.model_extra)

    # Test invalid data
    print("\nINVALID RECORD TEST")
    print("--------------------------")

    invalid_record = segment.model_dump()

    invalid_record["year"] = "not-a-year"

    try:

        LegalSegment.model_validate(
            invalid_record
        )

    except ValidationError as error:

        print("Validation correctly rejected the record:")
        print(error)

    else:

        raise AssertionError(
            "Invalid record was unexpectedly accepted"
        )


if __name__ == "__main__":

    main()
