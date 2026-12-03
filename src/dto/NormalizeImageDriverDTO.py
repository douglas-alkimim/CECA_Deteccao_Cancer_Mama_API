from dataclasses import dataclass


@dataclass(frozen=True)
class NormalizeImageDriverDTO:
    content: bytes
    content_type: str
    max_pixels: int
    max_dimension: int

