"""Bounded TTL cache, circuit breaker, sliding-window rate limiter, and WGS84 bbox helpers."""
from __future__ import annotations

import asyncio
import math
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Generic, Literal, TypeAlias, TypeVar

from app.errors import APIError

T = TypeVar("T")

ProviderOutcome: TypeAlias = Literal[
    "pending",
    "data",
    "empty",
    "stale_cache",
    "timeout",
    "rate_limited",
    "network_error",
    "provider_error",
    "disabled",
]


def classify_provider_failure(
    code: str,
    *,
    is_timeout: bool = False,
    status_code: int | None = None,
) -> ProviderOutcome:
    """Map a sanitized upstream failure into a stable health outcome."""
    normalized = code.upper()
    if is_timeout or "TIMEOUT" in normalized:
        return "timeout"
    if status_code == 429 or normalized in {"UPSTREAM_QUOTA_PROTECTED", "UPSTREAM_RATE_LIMITED"}:
        return "rate_limited"
    if normalized in {
        "UPSTREAM_NETWORK_ERROR",
        "UPSTREAM_CONNECTION_ERROR",
        "UPSTREAM_DNS_ERROR",
        "UPSTREAM_ERROR",
    }:
        return "network_error"
    if normalized.endswith("_NOT_CONFIGURED"):
        return "disabled"
    return "provider_error"


def coarse_cache_key(prefix: str, latitude: float, longitude: float, extra: str = "") -> str:
    """Build a cache key using coarse rounded coordinates (0.01 deg ~1.1 km)."""
    return f"{prefix}:{round(latitude, 2):.2f}:{round(longitude, 2):.2f}:{extra}"


def parse_and_validate_bbox(
    bbox_str: str,
    *,
    max_lon_span: float = 15.0,
    max_lat_span: float = 15.0,
) -> tuple[float, float, float, float]:
    """Validate WGS84 `min_lon,min_lat,max_lon,max_lat` order, range, and maximum area span."""
    parts = [p.strip() for p in bbox_str.split(",")]
    if len(parts) != 4:
        raise APIError(422, "VALIDATION_ERROR", "bbox must contain 4 comma-separated WGS84 coordinates (minLon,minLat,maxLon,maxLat).")
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    except ValueError as exc:
        raise APIError(422, "VALIDATION_ERROR", "bbox coordinates must be numeric.") from exc

    if not all(math.isfinite(x) for x in (min_lon, min_lat, max_lon, max_lat)):
        raise APIError(422, "VALIDATION_ERROR", "bbox coordinates must be finite numbers.")
    if min_lon < -180.0 or max_lon > 180.0 or min_lat < -90.0 or max_lat > 90.0:
        raise APIError(422, "VALIDATION_ERROR", "bbox coordinates out of WGS84 range.")
    if min_lon >= max_lon or min_lat >= max_lat:
        raise APIError(422, "VALIDATION_ERROR", "bbox must satisfy min_lon < max_lon and min_lat < max_lat.")
    if (max_lon - min_lon) > max_lon_span or (max_lat - min_lat) > max_lat_span:
        raise APIError(
            422,
            "VALIDATION_ERROR",
            f"Requested bbox exceeds maximum allowed span ({max_lon_span} deg lon x {max_lat_span} deg lat). Zoom in to query smaller regions.",
        )
    return min_lon, min_lat, max_lon, max_lat


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometres between WGS84 points."""
    r = 6371.0088
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def evaluate_freshness(observed_at: datetime | None, *, fresh_max_minutes: int = 120, stale_max_minutes: int = 720) -> str:
    """Compute honest freshness vocabulary without hardcoding one threshold for all providers."""
    if observed_at is None:
        return "unknown"
    ts = observed_at.replace(tzinfo=timezone.utc) if observed_at.tzinfo is None else observed_at.astimezone(timezone.utc)
    age_min = (datetime.now(timezone.utc) - ts).total_seconds() / 60.0
    if age_min < 0:
        # A provider timestamp in the future cannot be treated as current data.
        return "future"
    if age_min <= fresh_max_minutes:
        return "fresh"
    if age_min <= stale_max_minutes:
        return "delayed"
    return "stale"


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
        self._inflight: dict[str, asyncio.Task[T]] = {}
        self._lock = asyncio.Lock()

    async def run_coalesced(self, key: str, factory: Callable[[], Awaitable[T]]) -> T:
        """Share one in-flight load for identical public data requests.

        The shared task is shielded from an individual request cancellation so
        other waiters can still receive the result and populate the cache.
        """
        async with self._lock:
            task = self._inflight.get(key)
            if task is None:
                task = asyncio.create_task(factory())
                self._inflight[key] = task
                task.add_done_callback(lambda completed, cache_key=key: self._forget_inflight(cache_key, completed))
        return await asyncio.shield(task)

    def _forget_inflight(self, key: str, task: asyncio.Task[T]) -> None:
        if self._inflight.get(key) is task:
            self._inflight.pop(key, None)
        # Retrieve exceptions if every waiting request disconnected. Awaiters
        # still receive the same exception normally.
        if not task.cancelled():
            try:
                task.exception()
            except BaseException:
                pass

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


class ProviderCircuitBreaker:
    """Short-cooldown circuit breaker protecting upstream quotas on consecutive errors."""

    def __init__(self, *, failure_threshold: int = 3, cooldown_seconds: float = 45.0) -> None:
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._failures = 0
        self._opened_until = 0.0

    def is_open(self) -> bool:
        return time.monotonic() < self._opened_until

    def record_success(self) -> None:
        self._failures = 0
        self._opened_until = 0.0

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._opened_until = time.monotonic() + self._cooldown_seconds


class GlobalRateBudget:
    """Sliding-window rate guard for provider quota discipline (e.g. Nominatim 1 req/s, OpenAQ 60/min)."""

    def __init__(self, *, max_calls: int, window_seconds: float) -> None:
        self._max_calls = max(1, max_calls)
        self._window_seconds = max(0.5, window_seconds)
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire_or_raise(self, provider: str) -> None:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        async with self._lock:
            while self._timestamps and self._timestamps[0] <= cutoff:
                self._timestamps.popleft()
            if len(self._timestamps) >= self._max_calls:
                raise APIError(
                    429,
                    "UPSTREAM_QUOTA_PROTECTED",
                    f"{provider} request budget reached; retry shortly.",
                    headers={"Retry-After": str(max(1, int(self._window_seconds)))},
                )
            self._timestamps.append(now)


@dataclass
class AdapterHealth:
    provider: str
    # `loading` means configuration is present but this process has not yet
    # verified a request.  It deliberately does not imply upstream reachability.
    status: Literal["available", "stale", "disabled", "unavailable", "loading"]
    last_success_at: datetime | None = None
    note: str | None = None
    outcome: ProviderOutcome | None = None
    authentication_rejected: bool = False
