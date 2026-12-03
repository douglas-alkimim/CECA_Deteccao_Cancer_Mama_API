from unittest.mock import Mock

import pytest

from src.dto.NormalizedImageDriverDTO import NormalizedImageDriverDTO
from src.errors.DomainValidationError import DomainValidationError
from src.services.ImageNormalizationService import ImageNormalizationService


def test_enforces_byte_limit_before_driver_and_passes_structural_limits():
    driver = Mock()
    driver.normalizeImage.return_value = NormalizedImageDriverDTO(b"normalized", "image/png", "a" * 64, 2, 3)
    service = ImageNormalizationService(driver, max_bytes=8, max_pixels=100, max_dimension=20)

    result = service.normalizeImage(b"source", "image/png")

    assert result.content == b"normalized"
    dto = driver.normalizeImage.call_args.args[0]
    assert (dto.content, dto.content_type, dto.max_pixels, dto.max_dimension) == (
        b"source", "image/png", 100, 20
    )
    with pytest.raises(DomainValidationError) as failure:
        service.normalizeImage(b"123456789", "image/png")
    assert failure.value.code == "upload_too_large"
    assert driver.normalizeImage.call_count == 1


@pytest.mark.parametrize("driver_error", [
    "unsupported_image_type", "invalid_image", "image_dimensions_exceeded", "private-library-error"
])
def test_maps_driver_errors_to_stable_public_codes(driver_error):
    driver = Mock()
    driver.normalizeImage.side_effect = ValueError(driver_error)
    service = ImageNormalizationService(driver)

    with pytest.raises(DomainValidationError) as failure:
        service.normalizeImage(b"data", "image/png")

    expected = driver_error if driver_error != "private-library-error" else "invalid_image"
    assert failure.value.code == expected
    assert "private-library-error" not in str(failure.value)


def test_rejects_empty_content_and_invalid_configuration():
    with pytest.raises(ValueError, match="invalid_image_limits"):
        ImageNormalizationService(Mock(), max_bytes=0)
    with pytest.raises(DomainValidationError) as failure:
        ImageNormalizationService(Mock()).normalizeImage(b"", "image/png")
    assert failure.value.code == "invalid_image"
