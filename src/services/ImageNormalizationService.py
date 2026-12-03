from src.drivers.InterImageNormalizationDriver import InterImageNormalizationDriver
from src.dto.NormalizeImageDriverDTO import NormalizeImageDriverDTO
from src.dto.NormalizedImageDriverDTO import NormalizedImageDriverDTO
from src.errors.DomainValidationError import DomainValidationError


class ImageNormalizationService:
    def __init__(self, driver: InterImageNormalizationDriver, *, max_bytes: int = 20971520,
                 max_pixels: int = 40000000, max_dimension: int = 12000) -> None:
        if min(max_bytes, max_pixels, max_dimension) <= 0:
            raise ValueError("invalid_image_limits")
        self._driver = driver
        self.max_bytes = max_bytes
        self._max_pixels = max_pixels
        self._max_dimension = max_dimension

    def normalizeImage(self, content: bytes, content_type: str) -> NormalizedImageDriverDTO:
        if not isinstance(content, bytes) or not content:
            raise DomainValidationError("invalid_image", "Image is invalid")
        if len(content) > self.max_bytes:
            raise DomainValidationError("upload_too_large", "Upload is too large")
        try:
            return self._driver.normalizeImage(NormalizeImageDriverDTO(
                content=content, content_type=content_type,
                max_pixels=self._max_pixels, max_dimension=self._max_dimension,
            ))
        except ValueError as exc:
            code = str(exc)
            if code not in {"unsupported_image_type", "invalid_image", "image_dimensions_exceeded"}:
                code = "invalid_image"
            raise DomainValidationError(code, "Image is invalid") from None

