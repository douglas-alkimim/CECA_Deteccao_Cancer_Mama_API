from datetime import datetime, timezone
from uuid import uuid4

from src.dto.WebSessionDriverDTO import WebSessionDriverDTO


def test_preserves_session_state_and_user_status():
    now = datetime.now(timezone.utc)
    identifier = uuid4()
    dto = WebSessionDriverDTO(
        identifier, "owner", "Demo", "c" * 64, now, now, now, now, None, True
    )

    assert dto.session_id == identifier
    assert dto.revoked_at is None
    assert dto.user_is_active is True
