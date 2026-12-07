
import re
import unicodedata


QUESTION_PREFIX = re.compile(
    r"^(?:"
    r"quel(?:le)?s?\s+(?:est|sont)\s+"
    r"(?:(?:le|la|les|un|une|des)\s+)?"
    r"|comment\s+"
    r")",
    flags=re.IGNORECASE,
)


def normalize_legal_query(query: str) -> str:

    query = unicodedata.normalize("NFC", query)

    query = " ".join(query.split())

    if not query:
        raise ValueError("Query must not be empty.")

    normalized = QUESTION_PREFIX.sub(
        "",
        query,
        count=1,
    )

    normalized = normalized.rstrip("?").strip()

    return normalized or query
