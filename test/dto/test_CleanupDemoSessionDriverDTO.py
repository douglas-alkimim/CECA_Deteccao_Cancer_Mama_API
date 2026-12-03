from uuid import uuid4

import pytest

from src.dto.CleanupDemoSessionDriverDTO import CleanupDemoSessionDriverDTO


def test_cleanup_driver_request_requires_uuid():
    identifier = uuid4()
    assert CleanupDemoSessionDriverDTO(identifier).session_id == identifier
    with pytest.raises(ValueError):
        CleanupDemoSessionDriverDTO(str(identifier))
