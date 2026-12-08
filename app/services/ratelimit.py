# -*- coding: utf-8 -*-
"""限流：支持进程内滑动窗口（默认）与 Redis 分布式滑动窗口（多 Worker / 多副本共享）。"""
import logging
import threading
import time
import uuid
from collections import deque

from app.config import settings

logger = logging.getLogger("airobot.ratelimit")


class SlidingWindowLimiter:
    def __init__(self, limit_per_minute: int = 30, window_sec: float = 60.0) -> None:
        self.limit = limit_per_minute
        self.window_sec = window_sec
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()
        self.blocked = 0

    def allow(self, key: str) -> bool:
        """返回是否放行；超出窗口内上限则拦截。"""
        now = time.monotonic()
        with self._lock:
            queue = self._hits.setdefault(key, deque())
            while queue and now - queue[0] >= self.window_sec:
                queue.popleft()
            if len(queue) >= self.limit:
                self.blocked += 1
                return False
            queue.append(now)
            self._cleanup(now)
            return True

    def _cleanup(self, now: float | None = None, max_keys: int = 10_000) -> None:
        """清理过期僵尸 key，防止一次性随机 IP 造成内存泄漏。"""
        if len(self._hits) > max_keys:
            now = now if now is not None else time.monotonic()
            expired = [
                k for k, q in self._hits.items()
                if not q or (now - q[-1] >= self.window_sec)
            ]
            for key in expired:
                self._hits.pop(key, None)

    def stats(self) -> dict:
        with self._lock:
            return {
                "backend": "memory",
                "window_sec": self.window_sec,
                "limit_per_minute": self.limit,
                "blocked": self.blocked,
                "active_keys": len(self._hits),
            }


class RedisSlidingWindowLimiter:
    """基于 Redis ZSET 的分布式滑动窗口限流器，支持多 Worker / 多副本水平扩展。"""

    def __init__(
        self,
        redis_client,
        limit_per_minute: int = 30,
        window_sec: float = 60.0,
        prefix: str = "airobot:rl:",
    ) -> None:
        self._redis = redis_client
        self.limit = limit_per_minute
        self.window_sec = window_sec
        self.prefix = prefix
        self.blocked = 0

    def allow(self, key: str) -> bool:
        now = time.time()
        window_start = now - self.window_sec
        rkey = f"{self.prefix}{key}"
        member = f"{now}:{uuid.uuid4().hex[:8]}"
        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(rkey, 0, window_start)
        pipe.zcard(rkey)
        _, current_count = pipe.execute()
        if current_count >= self.limit:
            self.blocked += 1
            return False
        pipe = self._redis.pipeline()
        pipe.zadd(rkey, {member: now})
        pipe.expire(rkey, int(self.window_sec) + 5)
        pipe.execute()
        return True

    def stats(self) -> dict:
        return {
            "backend": "redis",
            "window_sec": self.window_sec,
            "limit_per_minute": self.limit,
            "blocked": self.blocked,
            "active_keys": 0,
        }


def build_limiter():
    """配置了 AIROBOT_REDIS_URL 且 Redis 可用时启用分布式限流，否则自动降级为进程内限流。"""
    if settings.redis_url:
        try:
            import redis
            client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2)
            client.ping()
            logger.info("✓ 已启用 Redis 分布式滑动窗口限流")
            return RedisSlidingWindowLimiter(client, limit_per_minute=settings.ratelimit_per_minute)
        except Exception as exc:
            logger.warning("⚠ Redis 限流初始化失败，降级为进程内限流: %s", exc)
    return SlidingWindowLimiter(limit_per_minute=settings.ratelimit_per_minute)


limiter = build_limiter()
