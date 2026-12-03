from dataclasses import asdict

from src.dto.AppUserDTO import AppUserDTO


def test_user_dto_preserves_source_and_active_state():
    dto = AppUserDTO("user-id", "Synthetic owner", "http://127.0.0.1:8123/images", False)

    assert asdict(dto) == {
        "id": "user-id", "name": "Synthetic owner",
        "image_base_url": "http://127.0.0.1:8123/images", "is_active": False,
    }
