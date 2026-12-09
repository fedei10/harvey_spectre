"""Exact and near-duplicate detection (D11).

Exact: hash of the normalized text. Near: MinHash over word 5-shingles with
LSH banding, verified by the estimated Jaccard similarity.
"""
import hashlib
import unicodedata
from collections import defaultdict

import numpy as np

from app.ai_engineering.legal_rag.corpus.signals import WORD, strip_markdown

PERMUTATIONS = 64
BANDS = 16
ROWS = PERMUTATIONS // BANDS
_random = np.random.default_rng(20261208)
_A = _random.integers(1, 2**63, PERMUTATIONS, dtype=np.uint64) | np.uint64(1)
_B = _random.integers(0, 2**63, PERMUTATIONS, dtype=np.uint64)


def normalized(text: str) -> str:
    """Words only, case- and markdown-insensitive. Digits are kept: two
    notices that differ only by an amount or a date are different records."""
    return " ".join(WORD.findall(unicodedata.normalize("NFKC", strip_markdown(text)).casefold()))


def exact_key(text: str) -> str:
    return hashlib.blake2b(normalized(text).encode(), digest_size=16).hexdigest()


def shingles(text: str, size: int = 5) -> set[str]:
    words = normalized(text).split()
    if len(words) < size:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i:i + size]) for i in range(len(words) - size + 1)}


def minhash(text: str) -> tuple[int, ...]:
    """64 multiply-shift hashes of each shingle's 64-bit digest (uint64 wraparound)."""
    grams = shingles(text)
    if not grams:
        return tuple([0] * PERMUTATIONS)
    base = np.fromiter(
        (int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "little") for g in grams),
        dtype=np.uint64, count=len(grams),
    )
    with np.errstate(over="ignore"):
        hashed = (base[:, None] * _A + _B) >> np.uint64(32)
    return tuple(hashed.min(axis=0).tolist())


def similarity(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    return sum(x == y for x, y in zip(a, b)) / PERMUTATIONS


class DuplicateIndex:
    """Streaming: `add` returns the duplicates already seen for this record.

    ponytail: in-memory LSH tables, fine for ~600k chunks on a laptop; move
    the bands to SQLite if the corpus grows by an order of magnitude.
    """

    def __init__(self, threshold: float = 0.85, min_chars: int = 200) -> None:
        self.threshold = threshold
        self.min_chars = min_chars
        self._exact: dict[str, str] = {}
        self._bands: list[dict[tuple, list[str]]] = [defaultdict(list) for _ in range(BANDS)]
        self._signatures: dict[str, tuple[int, ...]] = {}

    def add(self, record_id: str, text: str) -> list[tuple[str, str, float]]:
        """[(kind, other_id, similarity)], kind is "exact" or "near"."""
        key = exact_key(text)
        if key in self._exact:
            return [("exact", self._exact[key], 1.0)]
        self._exact[key] = record_id
        if len(text) < self.min_chars:
            return []  # Short boilerplate-like texts are handled by exact matching only.
        signature = minhash(text)
        candidates: set[str] = set()
        for band, table in enumerate(self._bands):
            bucket = signature[band * ROWS:(band + 1) * ROWS]
            candidates.update(table[bucket])
            table[bucket].append(record_id)
        self._signatures[record_id] = signature
        found = []
        for other in candidates:
            score = similarity(signature, self._signatures[other])
            if score >= self.threshold:
                found.append(("near", other, round(score, 3)))
        return sorted(found, key=lambda f: -f[2])[:5]
