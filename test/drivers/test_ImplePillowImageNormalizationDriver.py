import hashlib
import io

import pytest
from PIL import Image

from src.drivers.ImplePillowImageNormalizationDriver import ImplePillowImageNormalizationDriver
from src.dto.NormalizeImageDriverDTO import NormalizeImageDriverDTO


def imageBytes(format_name: str, *, size=(7, 5), metadata: bool = False) -> bytes:
    output = io.BytesIO()
    image = Image.new("RGBA", size, (16, 32, 64, 128))
    options = {"pnginfo": None} if format_name == "PNG" else {"exif": b"Exif\x00\x00private"}
    if not metadata:
        options = {}
    image.convert("RGB").save(output, format=format_name, **options)
    return output.getvalue()


@pytest.mark.parametrize(("format_name", "content_type"), [("PNG", "image/png"), ("JPEG", "image/jpeg")])
def test_normalizes_supported_single_frame_images_and_returns_digest(format_name, content_type):
    driver = ImplePillowImageNormalizationDriver()
    original = imageBytes(format_name, metadata=True)

    result = driver.normalizeImage(NormalizeImageDriverDTO(original, content_type, 100, 20))

    assert result.content_type == content_type
    assert (result.width, result.height) == (7, 5)
    assert result.sha256 == hashlib.sha256(result.content).hexdigest()
    with Image.open(io.BytesIO(result.content)) as normalized:
        assert normalized.mode == "RGB"
        assert normalized.info.get("exif") in (None, b"")


@pytest.mark.parametrize(
    ("content", "content_type", "error"),
    [
        (b"not-an-image", "image/png", "unsupported_image_type"),
        (b"\x89PNG\r\n\x1a\ntruncated", "image/png", "invalid_image"),
        (b"\xff\xd8\xfftruncated", "image/jpeg", "invalid_image"),
        (imageBytes("PNG"), "image/jpeg", "unsupported_image_type"),
        (imageBytes("PNG") + b"trailing-polyglot", "image/png", "invalid_image"),
        (imageBytes("JPEG") + b"trailing-polyglot", "image/jpeg", "invalid_image"),
    ],
)
def test_rejects_spoofed_truncated_and_mismatched_files(content, content_type, error):
    with pytest.raises(ValueError, match=error):
        ImplePillowImageNormalizationDriver().normalizeImage(
            NormalizeImageDriverDTO(content, content_type, 100, 20)
        )


def test_rejects_dimension_and_pixel_limits_before_persistence():
    content = imageBytes("PNG", size=(12, 12))

    with pytest.raises(ValueError, match="image_dimensions_exceeded"):
        ImplePillowImageNormalizationDriver().normalizeImage(
            NormalizeImageDriverDTO(content, "image/png", 100, 20)
        )


def test_applies_exif_orientation_and_strips_the_metadata():
    output = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (7, 5), "red").save(output, format="JPEG", exif=exif)

    result = ImplePillowImageNormalizationDriver().normalizeImage(
        NormalizeImageDriverDTO(output.getvalue(), "image/jpeg", 100, 20)
    )

    assert (result.width, result.height) == (5, 7)
    with Image.open(io.BytesIO(result.content)) as normalized:
        assert normalized.getexif().get(274) is None
