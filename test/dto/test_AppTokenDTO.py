from dataclasses import asdict

from src.dto.AppTokenDTO import AppTokenDTO


def test_token_listing_contains_status_and_label_but_never_raw_secret():
    dto = AppTokenDTO("token-id", "user-id", "synthetic", True)

    assert asdict(dto) == {
        "id": "token-id", "user_id": "user-id", "label": "synthetic", "is_active": True,
    }
    assert "token" not in asdict(dto)
