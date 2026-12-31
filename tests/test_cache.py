import asyncio

from app.cache import TTLCache


async def test_get_or_set_dedupes_concurrent_calls():
    cache, calls = TTLCache(), 0

    async def factory():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        return 42

    results = await asyncio.gather(*[cache.get_or_set("k", 60, factory) for _ in range(5)])
    assert results == [42] * 5 and calls == 1
    assert cache.stats()["hits"] == 4


async def test_expiry_and_none_not_cached():
    cache = TTLCache()
    cache.set("a", 1, ttl=-1)
    assert cache.get("a") is None

    async def none():
        return None
    assert await cache.get_or_set("b", 60, none) is None
    assert cache.get("b") is None
