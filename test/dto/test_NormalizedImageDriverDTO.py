from src.dto.NormalizedImageDriverDTO import NormalizedImageDriverDTO


def test_preserves_normalized_image_metadata():
    dto = NormalizedImageDriverDTO(b"image", "image/png", "a" * 64, 20, 10)

    assert (dto.content, dto.content_type, dto.sha256, dto.width, dto.height) == (
        b"image", "image/png", "a" * 64, 20, 10
    )
