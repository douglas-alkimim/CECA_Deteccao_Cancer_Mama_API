"""Atomic sliding-window quota using Redis server time, shared by API replicas."""
import uuid

from redis import Redis
from redis.exceptions import RedisError

from src.drivers.InterRateLimitDriver import InterRateLimitDriver


class ImpleRedisRateLimitDriver(InterRateLimitDriver):
    _SCRIPT = """
local clock = redis.call('TIME')
local now = clock[1] * 1000 + math.floor(clock[2] / 1000)
local window = tonumber(ARGV[2]) * 1000
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return math.max(1, math.ceil((tonumber(oldest[2]) + window - now) / 1000))
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return 0
"""

    def __init__(self, redis_url: str) -> None:
        try:
            self._redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        except Exception:
            raise ValueError("rate_limit_configuration_invalid") from None

    def consume(self, key: str, limit: int, window_seconds: int) -> int:
        if (not isinstance(key, str) or not key.startswith("cancer:rate:v2:")
                or type(limit) is not int or limit <= 0
                or type(window_seconds) is not int or window_seconds <= 0):
            raise ValueError("rate_limit_configuration_invalid")
        try:
            result = int(self._redis.eval(self._SCRIPT, 1, key, limit, window_seconds, uuid.uuid4().hex))
            if not 0 <= result <= window_seconds:
                raise ValueError("rate_limit_unavailable")
            return result
        except (RedisError, ValueError, TypeError):
            raise RuntimeError("rate_limit_unavailable") from None

    def close(self) -> None:
        self._redis.close()
