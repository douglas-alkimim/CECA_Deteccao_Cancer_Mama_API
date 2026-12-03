import pytest

from src.drivers.InterDemoCleanupDriver import InterDemoCleanupDriver


def test_demo_cleanup_interface_requires_cleanup_operation():
    class Incomplete(InterDemoCleanupDriver):
        pass

    with pytest.raises(TypeError):
        Incomplete()
    assert InterDemoCleanupDriver.__abstractmethods__ == {"cleanupDemoSession"}
