import os
from urllib.parse import urlsplit

import pytest
from sqlalchemy.engine import make_url

from src.drivers.ImpleDependencyHealthDriver import ImpleDependencyHealthDriver


def test_health_checks_real_disposable_postgres_and_redis():
    database_url, redis_url = os.environ.get("TEST_HTTP_DATABASE_URL"), os.environ.get("TEST_HTTP_REDIS_URL")
    if not database_url or not redis_url:
        pytest.skip("explicit disposable HTTP PostgreSQL and Redis URLs required")
    database, redis = make_url(database_url), urlsplit(redis_url)
    assert database.get_backend_name() == "postgresql" and database.database == "http_test_disposable"
    assert database.host in {"127.0.0.1", "localhost", "::1"} and not database.query
    assert redis.hostname in {"127.0.0.1", "localhost", "::1"} and redis.path == "/14"
    driver = ImpleDependencyHealthDriver(database_url, redis_url)
    try:
        assert driver.checkPostgres() and driver.checkRedis()
    finally:
        driver.close()


def test_unreachable_loopback_dependencies_are_false_without_exception_text():
    driver = ImpleDependencyHealthDriver("postgresql://synthetic:synthetic@127.0.0.1:1/http_test_disposable",
                                        "redis://127.0.0.1:1/14")
    try:
        assert driver.checkPostgres() is False
        assert driver.checkRedis() is False
    finally:
        driver.close()


def test_invalid_health_configuration_is_sanitized():
    with pytest.raises(ValueError, match="^dependency_health_configuration_invalid$"):
        ImpleDependencyHealthDriver("SYNTHETIC_PRIVATE_URL", "redis://127.0.0.1:1/14")
