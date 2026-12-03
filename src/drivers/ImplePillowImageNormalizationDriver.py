import hashlib
import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from src.drivers.InterImageNormalizationDriver import InterImageNormalizationDriver
from src.dto.NormalizeImageDriverDTO import NormalizeImageDriverDTO
from src.dto.NormalizedImageDriverDTO import NormalizedImageDriverDTO


class ImplePillowImageNormalizationDriver(InterImageNormalizationDriver):
    _PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
    _JPEG_MAGIC = b"\xff\xd8\xff"

    @classmethod
    def _detectedType(cls, content: bytes) -> str:
        if content.startswith(cls._PNG_MAGIC):
            if not content.endswith(b"IEND\xaeB`\x82"):
                raise ValueError("invalid_image")
            return "image/png"
        if content.startswith(cls._JPEG_MAGIC):
            if not content.endswith(b"\xff\xd9"):
                raise ValueError("invalid_image")
            return "image/jpeg"
        raise ValueError("unsupported_image_type")

    def normalizeImage(self, dto: NormalizeImageDriverDTO) -> NormalizedImageDriverDTO:
        detected = self._detectedType(dto.content)
        if dto.content_type not in {"image/png", "image/jpeg"} or dto.content_type != detected:
            raise ValueError("unsupported_image_type")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(dto.content)) as source:
                    if getattr(source, "n_frames", 1) != 1:
                        raise ValueError("invalid_image")
                    width, height = source.size
                    if (width < 1 or height < 1 or width > dto.max_dimension
                            or height > dto.max_dimension or width * height > dto.max_pixels):
                        raise ValueError("image_dimensions_exceeded")
                    source.load()
                    normalized = ImageOps.exif_transpose(source).convert("RGB")
                    output = io.BytesIO()
                    if detected == "image/png":
                        normalized.save(output, format="PNG", optimize=False)
                    else:
                        normalized.save(output, format="JPEG", quality=95, optimize=False,
                                        progressive=False, exif=b"")
        except ValueError:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ValueError("image_dimensions_exceeded") from None
        except (UnidentifiedImageError, OSError, SyntaxError):
            raise ValueError("invalid_image") from None
        content = output.getvalue()
        return NormalizedImageDriverDTO(
            content=content,
            content_type=detected,
            sha256=hashlib.sha256(content).hexdigest(),
            width=normalized.width,
            height=normalized.height,
        )

