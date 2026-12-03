import pytest

from src.drivers.InterMaintenanceQueueDriver import InterMaintenanceQueueDriver


def test_maintenance_queue_requires_publish_and_schedule():
    class Incomplete(InterMaintenanceQueueDriver):
        def publishCleanupDemoSessionJob(self, dto):
            pass

    with pytest.raises(TypeError):
        Incomplete()
    assert InterMaintenanceQueueDriver.__abstractmethods__ == {
        "publishCleanupDemoSessionJob", "scheduleCleanupDemoSessionJob"
    }
