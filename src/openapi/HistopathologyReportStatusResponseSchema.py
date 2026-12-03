from pydantic import BaseModel, ConfigDict, Field


class HistopathologyReportStatusResponseSchema(BaseModel):
    """Resposta GET /api/v1/laudo/{laudo_id}/status — polling leve.

    Campos retornados:

    | Campo | Tipo | Descrição |
    | ----- | ---- | --------- |
    | `laudo_id` | string (UUID) | Identificador público do laudo |
    | `status` | string | Estado atual do pipeline |
    | `stage` | string/null | Etapa atual (igual ao status na maioria dos casos) |
    | `progress` | integer/null | Progresso medido; null quando não disponível |
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
                    "status": "running_inference",
                    "stage": "running_inference",
                    "progress": None,
                }
            ]
        }
    )

    laudo_id: str = Field(..., description="Identificador público do laudo (UUID)")
    status: str = Field(..., description="Estado atual do pipeline")
    stage: str | None = Field(
        default=None, description="Etapa atual (igual ao status na maioria dos casos)"
    )
    progress: int | None = Field(
        default=None,
        description="Progresso medido 0–100; null quando indisponível",
        ge=0,
        le=100,
    )
