"""Stratified audit sampling for a manually verified reference set (D02).

Reservoir sampling per stratum keeps the pass streaming. Strata mix corpus,
language, kind, the auditor's worst severity and the decade, so rare but
important cells (Arabic articles with errors in the 1960s) are represented.
"""
import random
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class StratifiedSampler:
    per_stratum: int = 20
    seed: int = 13
    _seen: dict = field(default_factory=lambda: defaultdict(int))
    _kept: dict = field(default_factory=lambda: defaultdict(list))

    def __post_init__(self) -> None:
        self._random = random.Random(self.seed)

    @staticmethod
    def stratum(corpus: str, lang: str, kind: str, severity: str | None, year: int) -> tuple:
        return corpus, lang, kind, severity or "clean", f"{year // 10 * 10}s"

    def offer(self, stratum: tuple, record: dict) -> None:
        self._seen[stratum] += 1
        kept = self._kept[stratum]
        if len(kept) < self.per_stratum:
            kept.append(record)
            return
        slot = self._random.randrange(self._seen[stratum])
        if slot < self.per_stratum:
            kept[slot] = record

    def records(self):
        """Sampled records with their stratum and its population, for weighting."""
        for stratum, kept in sorted(self._kept.items()):
            for record in kept:
                yield {
                    **record,
                    "stratum": "|".join(stratum),
                    "stratum_population": self._seen[stratum],
                    # Filled in by the reviewer; the audit set's ground truth.
                    "verified": {"document_class": None, "text_quality": None, "metadata_correct": None, "notes": ""},
                }
