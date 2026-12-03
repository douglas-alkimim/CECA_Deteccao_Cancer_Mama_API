from datetime import datetime, timezone
from uuid import uuid4

from src.dto.CreateWebSessionDriverDTO import CreateWebSessionDriverDTO


def test_preserves_session_persistence_fields():
    now = datetime.now(timezone.utc)
    identifier = uuid4()
    dto = CreateWebSessionDriverDTO(identifier, "owner", "t" * 64, "c" * 64, now, now, now, now)

    assert (dto.session_id, dto.user_id, dto.token_hash, dto.csrf_hash) == (
        identifier, "owner", "t" * 64, "c" * 64
    )
