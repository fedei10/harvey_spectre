"""Phase XI: cache, circuit breaker, metrics, redaction, rate limiting."""
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.ai_engineering.legal_rag import resilience
from app.infrastructure.redis.rate_limit import RateLimiter


class Counting:
    def __init__(self, fail=0):
        self.calls, self.fail = 0, fail

    async def search(self, query, top_k=5, **kwargs):
        self.calls += 1
        if self.calls <= self.fail:
            raise ConnectionError("down")
        return [f"{query}:{top_k}"]


@pytest.mark.asyncio
async def test_cache_reuses_normalized_queries_and_expires():
    inner = Counting()
    cache = resilience.CachedRetriever(inner, ttl=60, size=2)
    assert await cache.search("Loi  n° 1") == await cache.search("loi n° 1")
    await cache.search("other")
    await cache.search("third")  # evicts the oldest
    await cache.search("loi n° 1")
    assert (inner.calls, cache.hits) == (4, 1)
    cache.ttl = 0
    await cache.search("third")
    assert inner.calls == 5


@pytest.mark.asyncio
async def test_circuit_opens_fails_fast_and_recovers():
    inner = Counting(fail=2)
    breaker = resilience.CircuitBreakerRetriever(inner, threshold=2, cooldown=60)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            await breaker.search("q")
    with pytest.raises(resilience.CircuitOpen):
        await breaker.search("q")
    assert inner.calls == 2 and breaker.state == "open"
    breaker.cooldown = 0  # cooldown elapsed: one trial goes through and closes it
    assert await breaker.search("q") == ["q:5"] and breaker.state == "closed"


@pytest.mark.asyncio
async def test_metrics_and_logs_never_contain_the_question(caplog):
    metrics = resilience.InstrumentedRetriever(Counting())
    with caplog.at_level("INFO", logger="legal_rag.retrieval"):
        await metrics.search("Mon CIN 01234567 et mon email ali@example.tn")
    assert "01234567" not in caplog.text and "ali@" not in caplog.text
    snapshot = metrics.snapshot()
    assert snapshot["calls"] == 1 and snapshot["p50_ms"] is not None


def test_redaction():
    text = "Appelez le +216 22 123 456 ou ali.b@mail.tn, CIN 01234567, loi n° 2016-71."
    assert resilience.redact(text) == "Appelez le <phone> ou <email>, CIN <id-number>, loi n° 2016-71."


@pytest.mark.asyncio
async def test_rate_limit_counts_per_user_and_falls_back_without_redis():
    from redis.exceptions import ConnectionError as RedisDown
    broken = MagicMock()  # redis.asyncio's pipeline() is a plain call
    broken.pipeline.side_effect = RedisDown("no redis")
    limiter = RateLimiter(limit=2, redis=broken)
    assert [(await limiter.hit("u1"))[0] for _ in range(3)] == [True, True, False]
    assert (await limiter.hit("u2"))[0]


@pytest.mark.asyncio
async def test_chat_dependency_returns_429_with_retry_after():
    from types import SimpleNamespace
    from app.api.dependencies import chat_rate_limit

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(rate_limiter=RateLimiter(limit=1))))
    await chat_rate_limit(request, {"id": "u"})
    with pytest.raises(HTTPException) as error:
        await chat_rate_limit(request, {"id": "u"})
    assert error.value.status_code == 429 and int(error.value.headers["Retry-After"]) > 0
