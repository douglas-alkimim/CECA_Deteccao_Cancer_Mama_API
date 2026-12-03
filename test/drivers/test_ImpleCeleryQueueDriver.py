"""Celery publication against explicitly opted-in disposable Redis DB 15."""
from datetime import datetime, timezone
import os
from urllib.parse import urlparse
from uuid import uuid4

from celery import Celery
import pytest
import redis

from src.drivers.ImpleCeleryQueueDriver import ImpleCeleryQueueDriver
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO

URL = os.environ.get("TEST_PROCESSING_REDIS_URL")
pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable processing Redis URL required")


@pytest.fixture
def broker():
    parsed = urlparse(URL)
    assert os.environ.get("TEST_PROCESSING_REDIS_DISPOSABLE") == "1"
    assert parsed.scheme == "redis" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    assert parsed.path == "/15" and not parsed.query
    client = redis.Redis.from_url(URL)
    assert client.ping() and client.dbsize() == 0, "disposable test DB must be empty"
    app = Celery("synthetic-processing-test", broker=URL)
    app.conf.update(task_default_queue="histopathology", task_serializer="json", accept_content=["json"],
                    task_publish_retry=False, broker_connection_retry=False)
    try:
        yield app, client
    finally:
        app.close()
        keys = list(client.scan_iter())
        if keys:
            client.delete(*keys)
        client.close()


def test_real_broker_publication_has_minimal_body_and_persistent_delivery(broker):
    app, client = broker
    job = ProcessHistopathologyReportJobDTO(str(uuid4()))
    ImpleCeleryQueueDriver(app).publishProcessReportJob(job)
    with app.connection_for_read() as connection:
        with connection.SimpleQueue("histopathology") as queue:
            message = queue.get(block=True, timeout=3)
            assert message.payload[0] == [{"laudo_id": job.laudo_id}]
            assert message.payload[1] == {}
            assert message.properties["delivery_mode"] == 2
            assert message.headers["task"] == "process_histopathology_report"
            assert message.headers.get("eta") is None
            message.ack()


def test_real_scheduled_delivery_is_published_before_ack_and_survives_requeue(broker):
    app, client = broker
    job = ProcessHistopathologyReportJobDTO(str(uuid4()))
    driver = ImpleCeleryQueueDriver(app)
    driver.publishProcessReportJob(job)
    with app.connection_for_read() as connection:
        with connection.SimpleQueue("histopathology") as queue:
            original = queue.get(block=True, timeout=3)
            before = datetime.now(timezone.utc)
            driver.scheduleProcessReportJob(job, 5)
            assert client.llen("histopathology") == 1
            original.ack()
            deferred = queue.get(block=True, timeout=3)
            assert deferred.payload[0] == [{"laudo_id": job.laudo_id}]
            eta = datetime.fromisoformat(deferred.headers["eta"])
            assert 4.9 <= (eta - before).total_seconds() < 8
            deferred.reject(requeue=True)
            recovered = queue.get(block=True, timeout=3)
            assert recovered.payload[0] == deferred.payload[0]
            assert recovered.headers["eta"] == deferred.headers["eta"]
            recovered.ack()


@pytest.mark.parametrize("delay", [-1, 1.5, True])
def test_invalid_scheduling_options_do_not_publish(broker, delay):
    app, client = broker
    with pytest.raises(ValueError):
        ImpleCeleryQueueDriver(app).scheduleProcessReportJob(ProcessHistopathologyReportJobDTO(str(uuid4())), delay)
    assert client.llen("histopathology") == 0
