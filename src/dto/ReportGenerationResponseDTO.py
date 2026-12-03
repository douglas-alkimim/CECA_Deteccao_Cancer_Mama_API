import re
from typing import Any

from pydantic import ValidationError

from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO


class ReportGenerationResponseDTO(ReportGenerationDriverDTO):
    """Public serialization of persisted provenance, without private metadata."""

    @classmethod
    def fromPersisted(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None
        public = {key: value[key] for key in cls.model_fields if key in value}
        for key in ("model_requested", "model_effective"):
            name = public.get(key)
            if name is not None and (
                not isinstance(name, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{0,255}", name)
                or any(part in name for part in ("//", ":/", ".."))
            ):
                public[key] = None
        try:
            return cls.model_validate(public).model_dump(mode="json")
        except ValidationError:
            # Unknown/partial legacy provenance must not invent a new origin.
            return None
