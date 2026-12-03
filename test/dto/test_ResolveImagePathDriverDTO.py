from dataclasses import asdict

from src.dto.ResolveImagePathDriverDTO import ResolveImagePathDriverDTO


def test_image_lookup_is_scoped_by_owner_and_image_id():
    dto = ResolveImagePathDriverDTO("authenticated-owner-id", 17)

    assert asdict(dto) == {"owner_id": "authenticated-owner-id", "image_id": 17}
