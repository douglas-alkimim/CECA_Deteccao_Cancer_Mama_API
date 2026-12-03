from unittest.mock import Mock
from uuid import uuid4

import pytest

from src.drivers.ImpleCeleryMaintenanceQueueDriver import ImpleCeleryMaintenanceQueueDriver
from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO


def test_maintenance_queue_publishes_minimal_persistent_payload_to_separate_queue():
    celery = Mock()
    job = CleanupDemoSessionJobDTO(str(uuid4()))
    driver = ImpleCeleryMaintenanceQueueDriver(celery)

    driver.publishCleanupDemoSessionJob(job)
    driver.scheduleCleanupDemoSessionJob(job, 30)

    celery.send_task.assert_any_call(
        "cleanup_demo_session", args=[{"session_id": job.session_id}],
        queue="maintenance", delivery_mode=2,
    )
    celery.send_task.assert_any_call(
        "cleanup_demo_session", args=[{"session_id": job.session_id}],
        queue="maintenance", delivery_mode=2, countdown=30,
    )


@pytest.mark.parametrize("delay", [-1, True, 1.5])
def test_maintenance_queue_rejects_invalid_delay(delay):
    celery = Mock()
    with pytest.raises(ValueError):
        ImpleCeleryMaintenanceQueueDriver(celery).scheduleCleanupDemoSessionJob(
            CleanupDemoSessionJobDTO(str(uuid4())), delay
        )
    celery.send_task.assert_not_called()
