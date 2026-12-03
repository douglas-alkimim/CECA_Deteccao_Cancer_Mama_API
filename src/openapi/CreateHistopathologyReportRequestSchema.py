from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.openapi.ModelVersionSchema import ModelVersionSchema


class CreateHistopathologyReportRequestSchema(BaseModel):
    """Corpo da requisição POST /api/v1/laudo."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "format": "default",
                    "image_id": 123,
                    "model": {
                        "llm_version": "v1",
                        "pre_diagnosis_version": "v0",
                    },
                    "patient_context": {},
                }
            ]
        }
    )

    image_id: int = Field(
        ...,
        description="ID inteiro da imagem na fonte cadastrada do proprietário",
        examples=[123],
        gt=0,
        strict=True,
    )
    model: ModelVersionSchema = Field(
        ...,
        description="Versões dos modelos de IA",
    )
    format: str = Field(
        default="default",
        description="Formato do laudo de saída",
        examples=["default"],
    )
    patient_context: dict[str, Any] | None = Field(
        default=None,
        description="Contexto clínico opcional (JSON serializável, sem blobs)",
        examples=[{}],
    )
