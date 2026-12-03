from pydantic import BaseModel, ConfigDict, model_validator

from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO
from src.dto.TextualReportContentDriverDTO import TextualReportContentDriverDTO


class TextualReportDriverDTO(BaseModel):
    """Legacy composed text or validated new content with separate provenance.

    Service composes new report_text using authoritative classification/scores.
    Structural validation alone does not validate clinical claims.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    report_text: str | None = None
    content: TextualReportContentDriverDTO | None = None
    report_generation: ReportGenerationDriverDTO | None = None

    def __init__(self, report_text: str | None = None, **data) -> None:
        super().__init__(report_text=report_text, **data)

    @model_validator(mode="after")
    def validateContent(self) -> "TextualReportDriverDTO":
        if self.content is None and (self.report_text is None or not self.report_text.strip()):
            raise ValueError("Textual result requires legacy text or structured content")
        if self.content is not None and self.report_generation is None:
            raise ValueError("Structured content requires adapter provenance")
        return self

    def toDict(self) -> dict:
        return self.model_dump(mode="json")
