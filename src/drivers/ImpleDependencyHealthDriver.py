from redis import Redis
from sqlalchemy import create_engine, text

from src.drivers.InterDependencyHealthDriver import InterDependencyHealthDriver


class ImpleDependencyHealthDriver(InterDependencyHealthDriver):
    def __init__(self, database_url: str, redis_url: str) -> None:
        self._engine = None
        try:
            self._engine = create_engine(database_url, pool_pre_ping=True, echo=False,
                                         hide_parameters=True, connect_args={"connect_timeout": 2})
            self._redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        except Exception:
            if self._engine is not None:
                self._engine.dispose()
            raise ValueError("dependency_health_configuration_invalid") from None

    def checkPostgres(self) -> bool:
        try:
            with self._engine.connect() as conn:
                return conn.execute(text("SELECT 1")).scalar_one() == 1
        except Exception:
            return False

    def checkRedis(self) -> bool:
        try:
            return self._redis.ping() is True
        except Exception:
            return False

    def close(self) -> None:
        self._engine.dispose()
        self._redis.close()
