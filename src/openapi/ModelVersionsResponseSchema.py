from pydantic import BaseModel, ConfigDict, Field


class PreDiagnosisVersionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    bundle_id: str | None = None
    research_only: bool
    available: bool
    roles: list[str]
    limitations: list[str]


class LlmVersionAvailabilitySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    available: bool


class ModelVersionsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active_pre_diagnosis_version: str = Field(description="Versão ativa segundo o marker reconciliado")
    pre_diagnosis_versions: list[PreDiagnosisVersionSchema]
    llm_versions: list[LlmVersionAvailabilitySchema]
