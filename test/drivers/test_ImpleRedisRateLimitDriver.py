"""Real Redis tests: require a loopback, disposable database selected explicitly."""
from concurrent.futures import ThreadPoolExecutor
import os
import time
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from redis import Redis

from src.drivers.ImpleRedisRateLimitDriver import ImpleRedisRateLimitDriver


@pytest.fixture
def redisDriver():
    url = os.environ.get("TEST_HTTP_REDIS_URL")
    if not url:
        pytest.skip("explicit disposable Redis TEST_HTTP_REDIS_URL required")
    parsed = urlsplit(url)
    assert parsed.scheme == "redis" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    assert parsed.path == "/14" and not parsed.query
    driver = ImpleRedisRateLimitDriver(url)
    redis = Redis.from_url(url)
    key = "cancer:rate:v2:test:" + uuid4().hex
    try:
        assert redis.ping()
        yield driver, redis, key, url
    finally:
        redis.delete(key)
        redis.close()
        driver.close()


def test_atomic_quota_is_shared_across_instances_and_concurrent_requests(redisDriver):
    driver, redis, key, url = redisDriver
    replica = ImpleRedisRateLimitDriver(url)
    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(lambda index: (driver if index % 2 else replica).consume(key, 10, 60), range(40)))
        assert results.count(0) == 10
        assert all(1 <= value <= 60 for value in results if value)
        assert redis.zcard(key) == 10 and 0 < redis.pttl(key) <= 60000
    finally:
        replica.close()


def test_window_uses_redis_server_time_and_recovers_after_expiry(redisDriver):
    driver, redis, key, _ = redisDriver
    assert driver.consume(key, 1, 1) == 0
    assert driver.consume(key, 1, 1) == 1
    time.sleep(1.05)
    assert driver.consume(key, 1, 1) == 0
    assert redis.zcard(key) == 1


def test_distinct_identity_keys_have_independent_quota(redisDriver):
    driver, redis, key, _ = redisDriver
    other = key + ":other"
    try:
        assert driver.consume(key, 1, 60) == 0
        assert driver.consume(key, 1, 60) > 0
        assert driver.consume(other, 1, 60) == 0
    finally:
        redis.delete(other)


def test_unreachable_redis_and_invalid_configuration_have_safe_errors():
    driver = ImpleRedisRateLimitDriver("redis://127.0.0.1:1/14")
    try:
        with pytest.raises(RuntimeError, match="^rate_limit_unavailable$"):
            driver.consume("cancer:rate:v2:test:synthetic", 10, 60)
    finally:
        driver.close()
    with pytest.raises(ValueError, match="^rate_limit_configuration_invalid$"):
        ImpleRedisRateLimitDriver("SYNTHETIC_PRIVATE_URL")
