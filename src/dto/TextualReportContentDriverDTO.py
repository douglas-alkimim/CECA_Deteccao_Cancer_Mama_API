import json
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_serializer, model_validator


class TextualReportContentDriverDTO(BaseModel):
    """Provider JSON response only; no provenance or authoritative numbers."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)

    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)] | None = None
    heatmap_description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)] | None = None
    limitations: Annotated[list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]], Field(min_length=1, max_length=10)] | None = None
    clinical_summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)] | None = None

    @model_validator(mode="after")
    def validateProfileShape(self) -> "TextualReportContentDriverDTO":
        if self.clinical_summary is not None:
            if self.summary is not None or self.heatmap_description is not None or self.limitations is not None:
                raise ValueError("V3 content cannot contain legacy fields")
        elif (self.summary is None or self.limitations is None
              or "heatmap_description" not in self.model_fields_set):
            raise ValueError("V2 content requires summary and limitations")
        return self

    @model_serializer
    def serializeProfile(self) -> dict:
        if self.clinical_summary is not None:
            return {"clinical_summary": self.clinical_summary}
        return {
            "summary": self.summary,
            "heatmap_description": self.heatmap_description,
            "limitations": self.limitations,
        }

    @classmethod
    def fromJson(cls, body: str) -> "TextualReportContentDriverDTO":
        if not isinstance(body, str) or len(body.encode("utf-8")) > 32768:
            raise ValueError("Textual response exceeds transport limit")
        try:
            data = json.loads(body)
        except (ValueError, TypeError) as error:
            raise ValueError("Invalid textual response JSON") from error
        return cls.model_validate(data)
