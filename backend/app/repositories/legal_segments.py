
from collections.abc import Iterator
from pathlib import Path

from pydantic import ValidationError

from app.schemas.legal_segment import LegalSegment


class DatasetRecordError(ValueError):
    """Raised when a JSONL record cannot be validated."""

    def __init__(
        self,
        path: Path,
        line_number: int,
        error: ValidationError,
    ):
        message = (
            f"Invalid dataset record at {path}:{line_number}\n"
            f"{error}"
        )

        super().__init__(message)


def iter_legal_segments(
    path: str | Path,
    limit: int | None = None,
) -> Iterator[LegalSegment]:
    """
    Read and validate JSONL records one at a time.

    Args:
        path: JSONL dataset path.
        limit: Maximum number of records to read.
               None means read the entire file.

    Yields:
        Validated LegalSegment objects.
    """

    dataset_path = Path(path)

    if limit is not None and limit <= 0:
        raise ValueError("limit must be greater than zero")

    records_yielded = 0

    with dataset_path.open("r", encoding="utf-8") as file:

        for line_number, line in enumerate(file, start=1):

            # Ignore empty lines
            if not line.strip():
                continue

            try:
                segment = LegalSegment.model_validate_json(line)

            except ValidationError as error:
                raise DatasetRecordError(
                    dataset_path,
                    line_number,
                    error,
                ) from error

            records_yielded += 1

            yield segment

            if limit is not None and records_yielded >= limit:
                return
