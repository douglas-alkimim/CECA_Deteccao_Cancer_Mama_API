from dataclasses import asdict

from src.dto.AuthTokenLookupDTO import AuthTokenLookupDTO


def test_token_lookup_keeps_resolved_user_state_without_token_material():
    dto = AuthTokenLookupDTO("user-id", "Synthetic owner", True)

    assert asdict(dto) == {"user_id": "user-id", "user_name": "Synthetic owner", "is_active": True}
    assert "token" not in asdict(dto)
