from src.dto.NormalizeImageDriverDTO import NormalizeImageDriverDTO


def test_preserves_image_input_and_limits():
    dto = NormalizeImageDriverDTO(b"source", "image/jpeg", 40_000_000, 12_000)

    assert dto.content == b"source"
    assert dto.max_pixels == 40_000_000
    assert dto.max_dimension == 12_000
