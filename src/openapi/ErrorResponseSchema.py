from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ErrorResponseSchema(BaseModel):
    """Formato padrão de erro da API."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "code": "image_not_found",
                    "message": "Image not found",
                    "details": {},
                    "correlation_id": "550e8400-e29b-41d4-a716-446655440000",
                }
            ]
        }
    )

    code: str = Field(..., description="Código estável de erro")
    message: str = Field(..., description="Mensagem segura para o cliente")
    details: dict[str, Any] = Field(
        default_factory=dict, description="Detalhes opcionais"
    )
    correlation_id: str = Field(..., description="ID de rastreamento da requisição")
