import pytest

from src.dto.ImagePathDriverDTO import ImagePathDriverDTO


def test_legacy_resolution_and_source_failure_distinction():
    assert ImagePathDriverDTO("http://synthetic/1", True).source_status is None
    missing = ImagePathDriverDTO("http://synthetic/2", False, "missing", "image_not_found")
    unavailable = ImagePathDriverDTO("http://synthetic/2", False, "unavailable", "image_source_unavailable")
    assert missing.source_status != unavailable.source_status


def test_accessibility_and_source_status_must_agree():
    with pytest.raises(ValueError):
        ImagePathDriverDTO("http://synthetic/1", True, "missing")
