from dataclasses import dataclass


@dataclass(frozen=True)
class NormalizedImageDriverDTO:
    content: bytes
    content_type: str
    sha256: str
    width: int
    height: int

