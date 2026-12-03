from uuid import uuid4

import pytest

from src.dto.CleanupDemoSessionRequestServiceDTO import CleanupDemoSessionRequestServiceDTO


def test_cleanup_request_requires_uuid():
    value = uuid4()
    assert CleanupDemoSessionRequestServiceDTO(value).session_id == value
    with pytest.raises(ValueError):
        CleanupDemoSessionRequestServiceDTO(str(value))
