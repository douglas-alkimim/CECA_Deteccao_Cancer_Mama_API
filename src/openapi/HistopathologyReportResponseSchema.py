from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO
from src.dto.ReportGenerationResponseDTO import ReportGenerationResponseDTO

from src.openapi.ModelVersionSchema import ModelVersionSchema


class ReportErrorSchema(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class HistopathologyReportResponseSchema(BaseModel):
    """Resposta GET /api/v1/laudo/{laudo_id} — processando, finalizado ou erro terminal.

    Campos retornados:

    | Campo | Tipo | Descrição |
    | ----- | ---- | --------- |
    | `laudo_id` | string (UUID) | Identificador público do laudo |
    | `status` | string | Estado do pipeline (`proc`, `finish`, `err_*`, etc.) |
    | `classification` | string/null | Classificação da IA após inferência |
    | `confidence` | number/null | Score de confiança (0–1) |
    | `route` | benigno/maligno/null | Rota do classificador binário composto |
    | `final_class` | string/null | Classe escolhida pelo ramo executado |
    | `binary_heatmap_base64` | string/null | Mapa da decisão binária em Base64 |
    | `heatmap_base64` | string/null | Mapa do ramo/classe final em Base64; mapa único no legado |
    | `input_image_base64` | string/null | Imagem original recebida, serializada em Base64 |
    | `report` | string/null | Laudo textual gerado |
    | `model` | object/null | Versões dos modelos utilizados |
    | `format` | string/null | Formato do laudo |
    | `created_at` | string/null | Data de criação (ISO-8601 UTC) |
    | `finished_at` | string/null | Data de conclusão (ISO-8601 UTC) |
    | `error` | object/null | Erro estruturado em estados terminais de falha |
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
                    "status": "proc",
                    "classification": None,
                    "confidence": None,
                    "heatmap_base64": None,
                    "input_image_base64": None,
                    "report": None,
                    "model": {
                        "llm_version": "v1",
                        "pre_diagnosis_version": "v0",
                    },
                    "format": "default",
                    "created_at": "2026-05-25T00:00:00Z",
                    "finished_at": None,
                    "error": None,
                },
                {
                    "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
                    "status": "finish",
                    "classification": "cancer",
                    "confidence": 0.982,
                    "heatmap_base64": "bW9jay1oZWF0bWFwLXBuZw==",
                    "input_image_base64": "iVBORw0KGgoAAAANSUhEUgAA...",
                    "report": "Laudo histopatológico automatizado...",
                    "model": {
                        "llm_version": "v1",
                        "pre_diagnosis_version": "v0",
                    },
                    "format": "default",
                    "created_at": "2026-05-25T00:00:00Z",
                    "finished_at": "2026-05-25T00:03:12Z",
                    "error": None,
                },
                {
                    "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
                    "status": "finish",
                    "classification": "PC",
                    "classification_label": "Carcinoma papilar",
                    "binary_classification": "maligno",
                    "confidence": 0.81,
                    "class_scores": {"DC": 0.08, "MC": 0.07, "PC": 0.81, "desconhecido": 0.04},
                    "binary_scores": {"benigno": 0.12, "maligno": 0.88},
                    "route": "maligno",
                    "final_class": "PC",
                    "branch_scores": {"DC": 0.08, "MC": 0.07, "PC": 0.81, "desconhecido": 0.04},
                    "binary_heatmap_base64": "YmluYXJ5LWhlYXRtYXA=",
                    "heatmap_base64": "YnJhbmNoLWhlYXRtYXA=",
                    "input_image_base64": "aW1hZ2U=",
                    "report": "Texto assistivo persistido...",
                    "model": {
                        "llm_version": "v3",
                        "pre_diagnosis_version": "breakhis-three-model-v3",
                        "bundle_id": "breakhis-three-model-v3-20261129",
                    },
                    "format": "default",
                    "created_at": "2026-12-03T12:00:00+00:00",
                    "finished_at": "2026-12-03T12:00:18+00:00",
                    "error": None,
                },
                {
                    "laudo_id": "550e8400-e29b-41d4-a716-446655440000",
                    "status": "err_image",
                    "classification": None,
                    "confidence": None,
                    "heatmap_base64": None,
                    "input_image_base64": None,
                    "report": None,
                    "model": {
                        "llm_version": "v1",
                        "pre_diagnosis_version": "v0",
                    },
                    "format": "default",
                    "created_at": "2026-05-25T00:00:00Z",
                    "finished_at": "2026-05-25T00:00:05Z",
                    "error": {
                        "code": "invalid_image",
                        "message": "Image could not be resolved",
                        "details": {},
                    },
                },
            ]
        }
    )

    laudo_id: str = Field(..., description="Identificador público do laudo (UUID)")
    status: str = Field(
        ...,
        description="Estado do pipeline",
        examples=["proc", "finish", "running_inference"],
    )
    classification: str | None = Field(
        default=None, description="Classificação da IA (após inferência)"
    )
    confidence: float | None = Field(
        default=None, description="Score de confiança (0–1)", ge=0, le=1
    )
    classification_label: str | None = Field(
        default=None, description="Rótulo persistido da classe vencedora; null no legado sem dados"
    )
    binary_classification: Literal["benigno", "maligno"] | None = Field(
        default=None, description="Equivalente binário da classe vencedora"
    )
    class_scores: dict[str, Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]] | None = Field(
        default=None, description="Scores persistidos por ID de classe"
    )
    binary_scores: dict[Literal["benigno", "maligno"], Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]] | None = Field(
        default=None, description="Somas dos scores por equivalente binário"
    )
    route: Literal["benigno", "maligno"] | None = Field(
        default=None, description="Rota escolhida pelo classificador binário composto"
    )
    final_class: str | None = Field(
        default=None, description="Classe vencedora no ramo executado"
    )
    branch_scores: dict[str, Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]] | None = Field(
        default=None, description="Scores somente das classes do ramo executado"
    )
    binary_heatmap_base64: str | None = Field(
        default=None,
        description=(
            "Mapa de relevância da decisão da rota binária composta (`route`) em Base64; "
            "null em modelos simples/legados"
        ),
    )
    binary_heatmap_features: HeatmapFeaturesDriverDTO | None = Field(
        default=None, description="Agregados do mapa de relevância binário"
    )
    heatmap_features: HeatmapFeaturesDriverDTO | None = Field(
        default=None, description="Agregados persistidos de relevância relativa; não são área tumoral"
    )
    report_generation: ReportGenerationResponseDTO | None = Field(
        default=None, description="Proveniência pública do texto persistido, sem prompt ou configuração privada"
    )
    heatmap_base64: str | None = Field(
        default=None,
        description=(
            "Mapa de relevância do ramo executado/classe final em Base64; nos "
            "modelos simples/legados, é o único mapa"
        ),
    )
    input_image_base64: str | None = Field(
        default=None, description="Imagem original recebida, serializada em Base64"
    )
    report: str | None = Field(default=None, description="Laudo textual gerado")
    model: ModelVersionSchema | None = Field(
        default=None, description="Versões dos modelos utilizados"
    )
    format: str | None = Field(default=None, description="Formato do laudo")
    created_at: str | None = Field(
        default=None, description="Data de criação (ISO-8601 UTC)"
    )
    finished_at: str | None = Field(
        default=None, description="Data de conclusão (ISO-8601 UTC)"
    )
    error: ReportErrorSchema | None = Field(
        default=None, description="Erro estruturado em estados terminais de falha"
    )
