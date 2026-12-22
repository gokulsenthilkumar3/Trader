import json
import threading
import time
from typing import Any

from app.core.config import settings

try:
    import redis  # type: ignore
except ImportError:  # pragma: no cover
    redis = None  # type: ignore


class CacheService:
    """Redis-backed JSON response cache with automatic thread-safe in-memory fallback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._mem: dict[str, tuple[float, str]] = {}
        self._client: Any | None = None
        self._redis_checked_at: float = 0.0
        self._redis_available: bool = False
        self._hits = 0
        self._misses = 0

    def _get_redis_client(self) -> Any | None:
        if redis is None or not settings.redis_url:
            return None
        now = time.monotonic()
        if self._redis_checked_at and (now - self._redis_checked_at) < 30.0:
            return self._client if self._redis_available else None  # also caches a failed attempt for 30s
        try:
            client = redis.Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=0.35,
                socket_timeout=0.5,
            )
            client.ping()
            self._client = client
            self._redis_available = True
            self._redis_checked_at = now
            return client
        except Exception:
            self._redis_available = False
            self._redis_checked_at = now
            return None

    def incr_counter(self, key: str, ttl_sec: int) -> int | None:
        """Shared fixed-window counter (Redis). Returns the new count, or None when Redis is not available."""
        client = self._get_redis_client()
        if client is None:
            return None
        try:
            n = int(client.incr(key))
            if n == 1:
                client.expire(key, ttl_sec)
            return n
        except Exception:
            return None

    def get_counter(self, key: str) -> int | None:
        client = self._get_redis_client()
        if client is None:
            return None
        try:
            raw = client.get(key)
            return int(raw) if raw is not None else 0
        except Exception:
            return None

    def delete_key(self, key: str) -> None:
        client = self._get_redis_client()
        if client is not None:
            try:
                client.delete(key)
            except Exception:
                pass

    def get_json(self, key: str) -> Any | None:
        client = self._get_redis_client()
        if client is not None:
            try:
                raw = client.get(key)
                if raw is not None:
                    self._hits += 1
                    return json.loads(raw)
                self._misses += 1
                return None
            except Exception:
                pass

        now = time.monotonic()
        with self._lock:
            entry = self._mem.get(key)
            if not entry:
                self._misses += 1
                return None
            exp, raw = entry
            if now > exp:
                del self._mem[key]
                self._misses += 1
                return None
            self._hits += 1
            return json.loads(raw)

    def set_json(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        ttl = ttl_seconds if ttl_seconds is not None else settings.cache_ttl_seconds
        payload = json.dumps(value, default=str)
        client = self._get_redis_client()
        if client is not None:
            try:
                client.setex(key, ttl, payload)
                return
            except Exception:
                pass

        with self._lock:
            self._mem[key] = (time.monotonic() + ttl, payload)

    def invalidate_prefix(self, prefix: str) -> int:
        removed = 0
        client = self._get_redis_client()
        if client is not None:
            try:
                keys = list(client.scan_iter(match=f"{prefix}*", count=200))
                if keys:
                    removed += int(client.delete(*keys))
            except Exception:
                pass

        with self._lock:
            to_del = [k for k in self._mem if k.startswith(prefix)]
            for k in to_del:
                del self._mem[k]
                removed += 1
        return removed

    def status(self) -> dict[str, Any]:
        client = self._get_redis_client()
        backend = "redis" if client is not None else "memory_fallback"
        keys_count = len(self._mem)
        if client is not None:
            try:
                keys_count = int(client.dbsize())
            except Exception:
                pass
        return {
            "backend": backend,
            "connected": backend == "redis",
            "hits": self._hits,
            "misses": self._misses,
            "cached_keys": keys_count,
            "ttl_seconds": settings.cache_ttl_seconds,
        }


cache_service = CacheService()
