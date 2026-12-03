from src.openapi.CreateHistopathologyReportResponseSchema import (
    CreateHistopathologyReportResponseSchema,
)
from src.openapi.ErrorResponseSchema import ErrorResponseSchema
from src.openapi.HistopathologyReportResponseSchema import (
    HistopathologyReportResponseSchema,
)
from src.openapi.HistopathologyReportStatusResponseSchema import (
    HistopathologyReportStatusResponseSchema,
)


def _error(status: int, description: str) -> dict:
    return {
        status: {
            "model": ErrorResponseSchema,
            "description": description,
        }
    }


_RATE_LIMIT_RESPONSES = {
    429: {"model": ErrorResponseSchema, "description": "Limite de requisições excedido",
          "headers": {"Retry-After": {"description": "Segundos até a próxima tentativa (1–60)",
                                      "schema": {"type": "integer", "minimum": 1, "maximum": 60}}}},
    **_error(503, "Controle compartilhado de requisições indisponível"),
}


CREATE_LAUDO_RESPONSES = {
    **_RATE_LIMIT_RESPONSES,
    **_error(400, "Payload inválido"),
    **_error(401, "Não autenticado"),
    **_error(403, "Sem permissão"),
    **_error(404, "Imagem inexistente"),
    **_error(409, "Conflito de negócio"),
    **_error(422, "Erro semântico (ex.: versão de modelo inválida)"),
    **_error(500, "Erro interno"),
    202: {
        "model": CreateHistopathologyReportResponseSchema,
        "description": "Job aceito — inferência será processada de forma assíncrona",
    },
}

UPLOAD_LAUDO_RESPONSES = {
    **CREATE_LAUDO_RESPONSES,
    **_error(413, "Arquivo excede o limite configurado"),
    **_error(415, "Tipo de imagem não suportado"),
    **_error(422, "Imagem inválida, truncada ou com dimensões excedidas"),
}

GET_LAUDO_RESPONSES = {
    **_RATE_LIMIT_RESPONSES,
    **_error(422, "Payload ou UUID inválido"),
    **_error(401, "Não autenticado"),
    **_error(403, "Sem permissão"),
    **_error(404, "Laudo não encontrado"),
    **_error(500, "Erro interno"),
    200: {
        "model": HistopathologyReportResponseSchema,
        "description": "Laudo concluído ou em estado terminal",
    },
    202: {
        "model": HistopathologyReportResponseSchema,
        "description": "Laudo ainda em processamento",
    },
}

GET_LAUDO_STATUS_RESPONSES = {
    **_RATE_LIMIT_RESPONSES,
    **_error(422, "Payload ou UUID inválido"),
    **_error(401, "Não autenticado"),
    **_error(403, "Sem permissão"),
    **_error(404, "Laudo não encontrado"),
    **_error(500, "Erro interno"),
    200: {
        "model": HistopathologyReportStatusResponseSchema,
        "description": "Status retornado",
    },
}


GET_PRE_REPORT_PDF_RESPONSES = {
    **_RATE_LIMIT_RESPONSES,
    **_error(422, "Payload ou UUID inválido"),
    **_error(401, "Não autenticado"),
    **_error(403, "Sem permissão"),
    **_error(404, "Laudo não encontrado"),
    **_error(409, "Laudo não concluído ou conteúdo indisponível"),
    **_error(500, "Erro interno"),
    200: {
        "description": "Pré-laudo em PDF",
        "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
    },
}
