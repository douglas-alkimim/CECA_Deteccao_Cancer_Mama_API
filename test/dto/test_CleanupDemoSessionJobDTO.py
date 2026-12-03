from uuid import uuid4

import pytest

from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO


def test_cleanup_job_roundtrip_contains_only_session_id():
    session_id = str(uuid4())
    assert CleanupDemoSessionJobDTO.fromDict({"session_id": session_id}).toDict() == {
        "session_id": session_id
    }


@pytest.mark.parametrize("payload", [
    {}, {"session_id": "invalid"}, {"session_id": str(uuid4()), "owner_id": "secret"},
])
def test_cleanup_job_rejects_invalid_or_extra_data(payload):
    with pytest.raises(ValueError):
        CleanupDemoSessionJobDTO.fromDict(payload)
