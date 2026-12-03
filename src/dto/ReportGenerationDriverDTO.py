from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator


class ReportGenerationDriverDTO(BaseModel):
    """Safe provenance; set by the adapter, never taken from provider output."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    llm_version: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    prompt_version: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    provider_requested: Literal["template", "ollama", "codex", "gemini", "openai"]
    provider_effective: Literal["template", "ollama", "codex", "gemini", "openai"]
    fallback: bool
    prompt_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
    config_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
    model_requested: Annotated[str, StringConstraints(min_length=1, max_length=256)] | None = None
    model_effective: Annotated[str, StringConstraints(min_length=1, max_length=256)] | None = None
    fallback_reason: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,127}$")] | None = None

    @model_validator(mode="after")
    def validateFallback(self) -> "ReportGenerationDriverDTO":
        if self.fallback:
            if self.provider_effective != "template" or self.provider_requested == "template" or self.fallback_reason is None:
                raise ValueError("Fallback requires template, requested provider and safe reason")
        elif self.fallback_reason is not None or self.provider_requested != self.provider_effective:
            raise ValueError("Direct generation must preserve provider without fallback reason")
        return self
