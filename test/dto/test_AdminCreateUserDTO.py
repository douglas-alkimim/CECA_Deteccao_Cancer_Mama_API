from dataclasses import asdict

from src.dto.AdminCreateUserDTO import AdminCreateUserDTO


def test_user_request_preserves_name_and_configured_image_source():
    dto = AdminCreateUserDTO("Synthetic owner", "http://127.0.0.1:8123/images")

    assert asdict(dto) == {
        "name": "Synthetic owner",
        "image_base_url": "http://127.0.0.1:8123/images",
    }
