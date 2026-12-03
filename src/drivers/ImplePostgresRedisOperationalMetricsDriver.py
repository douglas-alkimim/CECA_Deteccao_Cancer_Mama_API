"""Bounded, best-effort infrastructure observations; missing is not zero.

active_workers counts workers having a fresh, active, snapshot-coherent binding
of each required kind on that same worker. queue_depth counts ready messages in
the four default Celery Redis priority lists, excluding unacked/reserved/ETA.
"""
import math

from redis import Redis
from sqlalchemy import create_engine, text

from src.drivers.InterOperationalMetricsDriver import InterOperationalMetricsDriver


class ImplePostgresRedisOperationalMetricsDriver(InterOperationalMetricsDriver):
    def __init__(self, database_url, redis_url, *, heartbeat_ttl_seconds=60):
        if type(heartbeat_ttl_seconds) not in {int, float} or not math.isfinite(heartbeat_ttl_seconds) or heartbeat_ttl_seconds <= 0:
            raise ValueError("operational_metrics_configuration_invalid")
        self._ttl = heartbeat_ttl_seconds
        self._engine = create_engine(database_url, echo=False, hide_parameters=True,
            pool_size=1, max_overflow=0, pool_timeout=1,
            connect_args={"connect_timeout": 1})
        self._redis = Redis.from_url(redis_url, socket_connect_timeout=1, socket_timeout=1)

    def collectMetrics(self):
        values = {}
        try:
            with self._engine.connect() as connection:
                connection.execute(text("SET LOCAL statement_timeout=1000"))
                connection.execute(text("SET LOCAL lock_timeout=1000"))
                values["active_workers"] = float(connection.execute(text("""SELECT count(*) FROM worker_heartbeats w
                    WHERE w.is_ready AND 2 = (SELECT count(DISTINCT m.type)
                      FROM jsonb_each(COALESCE(w.metadata->'versions', '{}'::jsonb)) e
                      JOIN model_versions m ON e.key = m.type || ':' || m.version
                      WHERE m.is_active AND m.type IN ('classification','llm')
                        AND e.value->>'snapshot_hash' = m.metadata->>'snapshot_hash'
                        AND e.value->>'config_hash' = m.metadata->>'config_hash'
                        AND (e.value->>'heartbeat_at')::timestamptz > statement_timestamp() - (:ttl * interval '1 second'))"""),
                    {"ttl": self._ttl}).scalar_one())
        except Exception:
            pass
        try:
            with self._redis.pipeline(transaction=False) as pipe:
                for priority in (0, 3, 6, 9):
                    pipe.llen("histopathology" + ("\x06\x16" + str(priority) if priority else ""))
                values["queue_depth"] = float(sum(pipe.execute()))
        except Exception:
            pass
        return values

    def close(self):
        self._engine.dispose()
        self._redis.close()
