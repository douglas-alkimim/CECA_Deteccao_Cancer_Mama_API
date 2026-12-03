from pydantic import BaseModel, ConfigDict, Field

from src.openapi.ModelVersionSchema import ModelVersionSchema


class CreateHistopathologyReportResponseSchema(BaseModel):
    """Resposta 202 Accepted — solicitação aceita para processamento assíncrono.

    Campos retornados:

    | Campo | Tipo | Descrição |
    | ----- | ---- | --------- |
    | `laudo_id` | string (UUID) | Identificador público do laudo criado |
    | `status` | string | Estado inicial do pipeline (sempre `proc`) |
    | `model` | object | Versões dos modelos solicitados |
    | `format` | string | Formato do laudo de saída |
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
                    "status": "proc",
                    "model": {
                        "llm_version": "v1",
                        "pre_diagnosis_version": "v0",
                    },
                    "format": "default",
                }
            ]
        }
    )

    laudo_id: str = Field(..., description="Identificador público do laudo (UUID)")
    status: str = Field(..., description="Estado inicial do pipeline", examples=["proc"])
    model: ModelVersionSchema
    format: str = Field(..., examples=["default"])
