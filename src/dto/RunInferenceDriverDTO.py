from dataclasses import dataclass
from typing import Any


@dataclass
class RunInferenceDriverDTO:
    image_path: str
    patient_context: dict[str, Any] | None = None
    model_version: str = ""
    model_snapshot: dict[str, Any] | None = None
    image_bytes: bytes | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.model_version, str) or not self.model_version.strip():
            raise ValueError("Requested model version is required")
        if self.image_bytes is not None and not isinstance(self.image_bytes, bytes):
            raise ValueError("Image bytes must be bytes")
        has_path = isinstance(self.image_path, str) and bool(self.image_path.strip())
        has_bytes = isinstance(self.image_bytes, bytes) and bool(self.image_bytes)
        if has_path == has_bytes:
            raise ValueError("Exactly one image input is required")
