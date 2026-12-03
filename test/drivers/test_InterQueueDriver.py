import pytest

from src.drivers.InterQueueDriver import InterQueueDriver


def test_queue_contract_requires_both_publication_and_durable_scheduling():
    class IncompleteQueue(InterQueueDriver):
        def publishProcessReportJob(self, dto):
            pass

    with pytest.raises(TypeError):
        IncompleteQueue()
    assert InterQueueDriver.__abstractmethods__ == {"publishProcessReportJob", "scheduleProcessReportJob"}
