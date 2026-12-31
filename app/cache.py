"""Tiny in-process async TTL cache with hit/miss counters.

For multiple server instances swap this for Redis; the interface (get_or_set) stays the same.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any


class TTLCache:
    def __init__(self, max_items: int = 5_000) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self.max_items = max_items
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Any | None:
        item = self._data.get(key)
        if item is None:
            return None
        expires, value = item
        if expires < time.monotonic():
            self._data.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl: float) -> None:
        if len(self._data) >= self.max_items:
            # drop the entry that expires soonest
            oldest = min(self._data, key=lambda k: self._data[k][0])
            self._data.pop(oldest, None)
        self._data[key] = (time.monotonic() + ttl, value)

    async def get_or_set(self, key: str, ttl: float, factory: Callable[[], Awaitable[Any]]) -> Any:
        value = self.get(key)
        if value is not None:
            self.hits += 1
            return value
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:  # one upstream call per key even under concurrent requests
            value = self.get(key)
            if value is not None:
                self.hits += 1
                return value
            self.misses += 1
            value = await factory()
            if value is not None:
                self.set(key, value, ttl)
            return value
        
    def stats(self) -> dict[str, float]:
        total = self.hits + self.misses
        return {
            "items": len(self._data),
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hits / total, 3) if total else 0.0,
        }
