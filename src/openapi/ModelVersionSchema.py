from pydantic import BaseModel, ConfigDict, Field


class ModelVersionSchema(BaseModel):
    """Versões dos modelos de IA utilizados na solicitação."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"llm_version": "v1", "pre_diagnosis_version": "v0"},
            ]
        }
    )

    llm_version: str = Field(
        ...,
        description="Versão do LLM para geração textual do laudo",
        examples=["v1"],
    )
    pre_diagnosis_version: str = Field(
        ...,
        description="Versão do modelo histopatológico (classificação + heatmap)",
        examples=["v0"],
    )
    bundle_id: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Bundle imutável usado pela versão composta; null no legado",
    )
