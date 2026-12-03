from dataclasses import dataclass
from typing import Literal


@dataclass
class ImagePathDriverDTO:
    image_path: str
    exists: bool
    source_status: Literal["available", "missing", "unavailable"] | None = None
    error_code: str | None = None
    content_type: str | None = None

    def __post_init__(self) -> None:
        if self.source_status is not None:
            if self.source_status not in {"available", "missing", "unavailable"}:
                raise ValueError("Invalid image source status")
            if self.exists != (self.source_status == "available"):
                raise ValueError("Image accessibility and source status disagree")
