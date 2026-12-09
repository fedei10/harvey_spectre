"""Production wrappers around any retriever (roadmap Phase XI): caching,
a circuit breaker, metrics with privacy-safe logs. Each wraps the same
`search(query, top_k)` interface, so they stack in the lifespan."""
import hashlib
import logging
import re
import time
from collections import OrderedDict, deque

from app.schemas.legal_search import LegalSearchHit

logger = logging.getLogger("legal_rag.retrieval")

PII = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<email>"),
    (re.compile(r"(?<!\d)(?:\+?216[\s.-]?)?[2-9]\d(?:[\s.-]?\d{3}){2}(?!\d)"), "<phone>"),  # Tunisian numbers
    (re.compile(r"(?<![\d-])\d{8}(?![\d-])"), "<id-number>"),                                 # CIN: 8 digits
    (re.compile(r"\b[A-Z]{2}\d{2}(?:\s?\d{4}){4,6}\b"), "<iban>"),
]


def redact(text: str) -> str:
    """Privacy: questions describe people's situations; logs keep the shape only."""
    for pattern, label in PII:
        text = pattern.sub(label, text)
    return text


class CachedRetriever:
    """Caching: identical (query, top_k) within `ttl` seconds skip Elasticsearch.
    Keyed on the normalized query; bounded LRU so memory stays flat."""

    def __init__(self, inner, ttl: float = 600.0, size: int = 2048):
        self.inner, self.ttl, self.size = inner, ttl, size
        self._items: OrderedDict[tuple, tuple[float, list[LegalSearchHit]]] = OrderedDict()
        self.hits = self.misses = 0

    async def search(self, query: str, top_k: int = 5, **kwargs) -> list[LegalSearchHit]:
        key = (" ".join(query.casefold().split()), top_k, repr(sorted(kwargs.items())))
        cached = self._items.get(key)
        if cached and time.monotonic() - cached[0] < self.ttl:
            self._items.move_to_end(key)
            self.hits += 1
            return cached[1]
        self.misses += 1
        result = await self.inner.search(query, top_k=top_k, **kwargs)
        self._items[key] = (time.monotonic(), result)
        if len(self._items) > self.size:
            self._items.popitem(last=False)
        return result

    def clear(self) -> None:
        """Call after an index promotion (D17) so answers follow the new version."""
        self._items.clear()


class CircuitOpen(ConnectionError):
    """Raised instead of waiting on a backend that is known to be down."""


class CircuitBreakerRetriever:
    """Reliability: after `threshold` consecutive failures, fail fast for
    `cooldown` seconds, then let one trial request through."""

    def __init__(self, inner, threshold: int = 5, cooldown: float = 30.0):
        self.inner, self.threshold, self.cooldown = inner, threshold, cooldown
        self.failures, self.opened_at = 0, None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        return "half_open" if time.monotonic() - self.opened_at >= self.cooldown else "open"

    async def search(self, query: str, top_k: int = 5, **kwargs) -> list[LegalSearchHit]:
        if self.state == "open":
            raise CircuitOpen("Legal search is temporarily unavailable.")
        try:
            result = await self.inner.search(query, top_k=top_k, **kwargs)
        except Exception:
            self.failures += 1
            if self.failures >= self.threshold or self.state == "half_open":
                self.opened_at = time.monotonic()
            raise
        self.failures, self.opened_at = 0, None
        return result


class InstrumentedRetriever:
    """Observability: latency percentiles, error and empty-result rates, and
    one structured log line per search with a query hash instead of the text."""

    def __init__(self, inner, window: int = 1000):
        self.inner = inner
        self.latencies: deque[float] = deque(maxlen=window)
        self.calls = self.errors = self.empty = 0

    async def search(self, query: str, top_k: int = 5, **kwargs) -> list[LegalSearchHit]:
        started = time.perf_counter()
        self.calls += 1
        digest = hashlib.sha256(query.encode()).hexdigest()[:12]
        try:
            result = await self.inner.search(query, top_k=top_k, **kwargs)
        except Exception as error:
            self.errors += 1
            logger.warning("legal_search error query=%s error=%s", digest, type(error).__name__)
            raise
        elapsed = (time.perf_counter() - started) * 1000
        self.latencies.append(elapsed)
        self.empty += not result
        logger.info("legal_search query=%s chars=%d top_k=%d hits=%d ms=%.1f",
                    digest, len(query), top_k, len(result), elapsed)
        return result

    def snapshot(self) -> dict:
        ordered = sorted(self.latencies)
        pick = lambda p: round(ordered[min(len(ordered) - 1, int(p * len(ordered)))], 1) if ordered else None
        return {"calls": self.calls, "errors": self.errors, "empty_results": self.empty,
                "p50_ms": pick(0.5), "p95_ms": pick(0.95), "p99_ms": pick(0.99)}
