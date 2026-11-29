"""Bounded in-memory TTL cache and adapter health tracking."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Generic, Literal, TypeVar

T = TypeVar("T")


def coarse_cache_key(prefix: str, latitude: float, longitude: float, extra: str = "") -> str:
    """Build a cache key using coarse rounded coordinates (0.01 deg ~1.1 km)."""
    return f"{prefix}:{round(latitude, 2):.2f}:{round(longitude, 2):.2f}:{extra}"


@dataclass(frozen=True)
class CacheLookup(Generic[T]):
    value: T
    fresh: bool
    cached_at: datetime


class BoundedTTLCache(Generic[T]):
    """Async-safe LRU-bounded in-memory cache with fresh and stale TTL windows."""

    def __init__(self, *, max_entries: int = 256, fresh_ttl_seconds: int = 900, stale_ttl_seconds: int = 21600) -> None:
        self._max_entries = max(8, max_entries)
        self._fresh_ttl_seconds = max(1, fresh_ttl_seconds)
        self._stale_ttl_seconds = max(self._fresh_ttl_seconds, stale_ttl_seconds)
        self._entries: OrderedDict[str, tuple[T, datetime]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, key: str, *, allow_stale: bool = False) -> CacheLookup[T] | None:
        now = datetime.now(timezone.utc)
        async with self._lock:
            item = self._entries.get(key)
            if item is None:
                return None
            value, cached_at = item
            age = (now - cached_at).total_seconds()
            if age > self._stale_ttl_seconds:
                self._entries.pop(key, None)
                return None
            is_fresh = age <= self._fresh_ttl_seconds
            if not is_fresh and not allow_stale:
                return None
            self._entries.move_to_end(key)
            return CacheLookup(value=value, fresh=is_fresh, cached_at=cached_at)

    async def set(self, key: str, value: T) -> None:
        now = datetime.now(timezone.utc)
        async with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
            self._entries[key] = (value, now)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)


@dataclass
class AdapterHealth:
    provider: str
    status: Literal["available", "stale", "disabled", "unavailable", "demo"]
    last_success_at: datetime | None = None
    note: str | None = None
