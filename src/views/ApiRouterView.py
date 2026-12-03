from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from src.dto.AuthContextDTO import AuthContextDTO
from src.controllers.AdminUserManagementController import AdminUserManagementController
from src.controllers.AuthenticateController import AuthenticateController
from src.controllers.RateLimitController import RateLimitController
from src.controllers.WebSessionController import WebSessionController
from src.errors.AuthenticationError import AuthenticationError
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError
from src.errors.NotFoundError import NotFoundError
from src.openapi.CreateHistopathologyReportRequestSchema import (
    CreateHistopathologyReportRequestSchema,
)
from src.openapi.CreateHistopathologyReportResponseSchema import (
    CreateHistopathologyReportResponseSchema,
)
from src.openapi.ErrorResponseSchema import ErrorResponseSchema
from src.openapi.HistopathologyReportResponseSchema import (
    HistopathologyReportResponseSchema,
    ReportErrorSchema,
)
from src.openapi.HistopathologyReportStatusResponseSchema import (
    HistopathologyReportStatusResponseSchema,
)
from src.openapi.ModelVersionSchema import ModelVersionSchema
from src.openapi.OpenApiResponses import (
    CREATE_LAUDO_RESPONSES,
    GET_LAUDO_RESPONSES,
    GET_LAUDO_STATUS_RESPONSES,
    GET_PRE_REPORT_PDF_RESPONSES,
    UPLOAD_LAUDO_RESPONSES,
)
from src.views.CreateHistopathologyReportView import CreateHistopathologyReportView
from src.views.GetHistopathologyReportStatusView import GetHistopathologyReportStatusView
from src.views.GetHistopathologyReportView import GetHistopathologyReportView
from src.views.GetPreReportPdfView import GetPreReportPdfView
from src.views.HttpContextView import HttpContextView
from src.views.ListModelVersionsView import ListModelVersionsView
from src.views.UploadHistopathologyReportView import UploadHistopathologyReportView
from src.openapi.ModelVersionsResponseSchema import ModelVersionsResponseSchema


class ApiRouterView:
    def __init__(
        self,
        auth_driver: AuthenticateController,
        create_view: CreateHistopathologyReportView,
        get_view: GetHistopathologyReportView,
        status_view: GetHistopathologyReportStatusView,
        pdf_view: GetPreReportPdfView,
        admin_controller: AdminUserManagementController,
        admin_login: str,
        admin_password: str,
        rate_limit_controller: RateLimitController | None = None,
        versions_view: ListModelVersionsView | None = None,
        web_session_controller: WebSessionController | None = None,
        upload_view: UploadHistopathologyReportView | None = None,
    ) -> None:
        self._auth_driver = auth_driver
        self._create_view = create_view
        self._get_view = get_view
        self._status_view = status_view
        self._pdf_view = pdf_view
        self._admin_controller = admin_controller
        self._admin_login = admin_login
        self._admin_password = admin_password
        self._rate_limit_controller = rate_limit_controller
        self._versions_view = versions_view
        self._web_session_controller = web_session_controller
        self._upload_view = upload_view
        self.router = APIRouter(
            prefix="/api/v1",
            dependencies=[Depends(self._setAuthenticatedResponseHeaders)],
        )

        self.router.add_api_route(
            "/laudo",
            self._createLaudo,
            methods=["POST"],
            status_code=202,
            tags=["Laudos"],
            summary="Criar solicitação de laudo histopatológico",
            description=(
                "Registra a solicitação, persiste no banco e publica job assíncrono. "
                "A inferência **não** ocorre neste request."
            ),
            response_model=CreateHistopathologyReportResponseSchema,
            responses=CREATE_LAUDO_RESPONSES,
        )
        if self._upload_view is not None:
            self.router.add_api_route(
                "/laudo/upload", self._createUpload, methods=["POST"], status_code=202,
                tags=["Laudos"], summary="Criar laudo por upload PNG/JPEG",
                description=(
                    "Entrada atual por `multipart/form-data`. Normaliza e persiste uma "
                    "imagem PNG/JPEG antes de publicar o mesmo job assíncrono do endpoint "
                    "legado. Consulte `/api/v1/model-versions` e envie `file`, `format`, "
                    "`llm_version` e `pre_diagnosis_version`."
                ),
                response_model=CreateHistopathologyReportResponseSchema,
                responses=UPLOAD_LAUDO_RESPONSES,
            )
        self.router.add_api_route(
            "/laudo/{laudo_id}",
            self._getLaudo,
            methods=["GET"],
            tags=["Laudos"],
            summary="Consultar laudo completo",
            description=(
                "Retorna estado completo do laudo (processando, finalizado ou erro terminal). "
                "No bundle composto, `binary_heatmap_base64` explica a rota binária e "
                "`heatmap_base64` explica a classe final do ramo executado. Em modelos "
                "legados existe somente `heatmap_base64`; campos compostos são `null`."
            ),
            response_model=HistopathologyReportResponseSchema,
            responses=GET_LAUDO_RESPONSES,
        )
        self.router.add_api_route(
            "/laudo/{laudo_id}/status",
            self._getLaudoStatus,
            methods=["GET"],
            tags=["Laudos"],
            summary="Consultar status do laudo",
            description="Endpoint leve para polling de status, etapa e progresso.",
            response_model=HistopathologyReportStatusResponseSchema,
            responses=GET_LAUDO_STATUS_RESPONSES,
        )
        self.router.add_api_route(
            "/laudo/{laudo_id}/pre-laudo.pdf",
            self._getPreReportPdf,
            methods=["GET"],
            tags=["Laudos"],
            summary="Baixar pré-laudo em PDF",
            description=(
                "Gera um PDF com classificação prevista, imagem original e "
                "mapas de relevância após a conclusão do laudo. O bundle composto "
                "apresenta separadamente o mapa binário e o mapa do ramo."
            ),
            response_model=None,
            responses=GET_PRE_REPORT_PDF_RESPONSES,
        )
        if self._versions_view is not None:
            self.router.add_api_route(
                "/model-versions", self._listModelVersions, methods=["GET"], tags=["Modelos"],
                summary="Listar versões de modelo disponíveis",
                response_model=ModelVersionsResponseSchema,
            )
        self.router.add_api_route(
            "/admin/users",
            self._adminCreateUser,
            methods=["POST"],
            tags=["Admin"],
            summary="Admin - criar usuário",
        )
        self.router.add_api_route(
            "/admin/users",
            self._adminListUsers,
            methods=["GET"],
            tags=["Admin"],
            summary="Admin - listar usuários",
        )
        self.router.add_api_route(
            "/admin/users/{user_id}",
            self._adminDeleteUser,
            methods=["DELETE"],
            tags=["Admin"],
            summary="Admin - deletar usuário",
        )
        self.router.add_api_route(
            "/admin/tokens",
            self._adminCreateToken,
            methods=["POST"],
            tags=["Admin"],
            summary="Admin - criar token de usuário",
        )
        self.router.add_api_route(
            "/admin/tokens",
            self._adminListTokens,
            methods=["GET"],
            tags=["Admin"],
            summary="Admin - listar tokens",
        )
        self.router.add_api_route(
            "/admin/tokens/{token_id}",
            self._adminDeleteToken,
            methods=["DELETE"],
            tags=["Admin"],
            summary="Admin - revogar token",
        )

    def _correlationId(self, request: Request) -> str:
        return HttpContextView.correlationId(request)

    def _setAuthenticatedResponseHeaders(self, response: Response) -> None:
        response.headers["Cache-Control"] = "no-store"

    def _rateLimit(self, request: Request, auth: AuthContextDTO, operation: str) -> JSONResponse | None:
        if self._rate_limit_controller is None:
            return None
        try:
            retry_after = self._rate_limit_controller.check(auth.owner_id, operation)
        except InfrastructureError:
            return self._errorResponse(request, "rate_limit_unavailable", "Request limit service unavailable", 503)
        if retry_after:
            response = self._errorResponse(request, "rate_limit_exceeded", "Request limit exceeded", 429)
            response.headers["Retry-After"] = str(max(1, min(60, int(retry_after))))
            return response
        return None

    def _authenticate(self, authorization: str | None) -> AuthContextDTO:
        if not authorization or not authorization.startswith("Bearer "):
            raise AuthenticationError("unauthorized", "Authentication required")
        token = authorization[7:].strip()
        return self._auth_driver.validateBearerToken(token)

    def _authenticateRequest(self, request: Request, authorization: str | None) -> AuthContextDTO:
        cookie = request.cookies.get("histopathology_demo_session")
        if authorization and cookie:
            raise AuthenticationError("unauthorized", "Use exactly one authentication mechanism")
        if authorization:
            return self._authenticate(authorization)
        if self._web_session_controller is not None:
            return self._web_session_controller.authenticate(cookie)
        raise AuthenticationError("unauthorized", "Authentication required")

    def _authenticateMutation(self, request: Request, authorization: str | None,
                              csrf_token: str | None, origin: str | None) -> AuthContextDTO:
        cookie = request.cookies.get("histopathology_demo_session")
        if authorization and cookie:
            raise AuthenticationError("unauthorized", "Use exactly one authentication mechanism")
        if authorization:
            return self._authenticate(authorization)
        if self._web_session_controller is not None:
            return self._web_session_controller.authenticateMutation(cookie, csrf_token, origin)
        raise AuthenticationError("unauthorized", "Authentication required")

    def _authenticateAdmin(
        self, admin_login: str | None, admin_password: str | None
    ) -> None:
        if admin_login != self._admin_login or admin_password != self._admin_password:
            raise AuthenticationError("unauthorized", "Invalid admin credentials")

    def _errorResponse(
        self,
        request: Request,
        code: str,
        message: str,
        status: int,
        details: dict | None = None,
    ) -> JSONResponse:
        messages = {
            "unauthorized": "Authentication required", "forbidden": "Access denied",
            "invalid_payload": "Invalid request payload", "invalid_model_version": "Invalid model version",
            "report_not_found": "Report not found", "image_not_found": "Image not found",
            "user_not_found": "User not found", "report_not_ready": "Report is not ready",
            "report_assets_unavailable": "Report assets are unavailable",
            "queue_publish_failed": "Unable to publish report job",
            "image_source_unavailable": "Image source is unavailable",
            "model_registry_unavailable": "Model registry is unavailable",
            "rate_limit_exceeded": "Request limit exceeded",
            "rate_limit_unavailable": "Request limit service unavailable",
            "invalid_credentials": "Invalid credentials", "invalid_origin": "Origin is not trusted",
            "csrf_failed": "CSRF validation failed", "upload_too_large": "Upload is too large",
            "unsupported_image_type": "Unsupported image type", "invalid_image": "Image is invalid",
            "image_dimensions_exceeded": "Image dimensions exceed the configured limit",
            "internal_error": "An unexpected error occurred",
        }
        if code not in messages:
            code, status = "internal_error", 500
        if code == "rate_limit_unavailable":
            status = 503
        body = ErrorResponseSchema(
            code=code,
            message=messages[code],
            correlation_id=self._correlationId(request),
            details={},
        )
        return JSONResponse(
            status_code=status,
            content=body.model_dump(),
            headers={"Cache-Control": "no-store"},
        )

    def _mapReportResponse(self, body: dict) -> HistopathologyReportResponseSchema:
        error = body.get("error")
        model = body.get("model")
        return HistopathologyReportResponseSchema(
            laudo_id=body["laudo_id"],
            status=body["status"],
            classification=body.get("classification"),
            confidence=body.get("confidence"),
            classification_label=body.get("classification_label"),
            binary_classification=body.get("binary_classification"),
            class_scores=body.get("class_scores"),
            binary_scores=body.get("binary_scores"),
            heatmap_features=body.get("heatmap_features"),
            report_generation=body.get("report_generation"),
            route=body.get("route"),
            final_class=body.get("final_class"),
            branch_scores=body.get("branch_scores"),
            binary_heatmap_base64=body.get("binary_heatmap_base64"),
            binary_heatmap_features=body.get("binary_heatmap_features"),
            heatmap_base64=body.get("heatmap_base64"),
            input_image_base64=body.get("input_image_base64"),
            report=body.get("report"),
            model=ModelVersionSchema(**model) if model else None,
            format=body.get("format"),
            created_at=body.get("created_at"),
            finished_at=body.get("finished_at"),
            error=ReportErrorSchema(**error) if error else None,
        )

    def _createLaudo(
        self,
        request: Request,
        body: CreateHistopathologyReportRequestSchema,
        authorization: str | None = Header(
            default=None,
            description="Token opaco ou token de desenvolvimento",
            examples=["Bearer dev-token"],
        ),
    ) -> CreateHistopathologyReportResponseSchema | JSONResponse:
        try:
            auth_ctx = self._authenticate(authorization)
            limited = self._rateLimit(request, auth_ctx, "POST")
            if limited is not None:
                return limited
            trace_context = getattr(request.state, "trace_context", None)
            kwargs = {"correlation_id": self._correlationId(request)}
            if trace_context is not None:
                kwargs["trace_context"] = trace_context
            _status, result = self._create_view.post(body.model_dump(), auth_ctx, **kwargs)
            return CreateHistopathologyReportResponseSchema(
                laudo_id=result["laudo_id"],
                status=result["status"],
                model=ModelVersionSchema(**result["model"]),
                format=result["format"],
            )
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except AuthorizationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 403)
        except NotFoundError as exc:
            return self._errorResponse(request, exc.code, exc.message, 404)
        except DomainValidationError as exc:
            http_status = 422 if exc.code == "invalid_model_version" else 400
            return self._errorResponse(
                request, exc.code, exc.message, http_status, exc.details
            )
        except InfrastructureError as exc:
            return self._errorResponse(request, exc.code, exc.message, 500)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    async def _createUpload(
        self,
        request: Request,
        file: UploadFile = File(..., description="Uma imagem PNG ou JPEG"),
        format: str = Form(default="default"),
        llm_version: str = Form(default="v2"),
        pre_diagnosis_version: str = Form(default="breakhis-three-model-v3"),
        authorization: str | None = Header(default=None),
        csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
        origin: str | None = Header(default=None),
    ) -> CreateHistopathologyReportResponseSchema | JSONResponse:
        try:
            auth_ctx = self._authenticateMutation(request, authorization, csrf_token, origin)
            limited = self._rateLimit(request, auth_ctx, "UPLOAD")
            if limited is not None:
                return limited
            _status, result = await self._upload_view.post(
                file, auth_ctx, format=format, llm_version=llm_version,
                pre_diagnosis_version=pre_diagnosis_version,
                correlation_id=self._correlationId(request),
                trace_context=getattr(request.state, "trace_context", None),
            )
            return CreateHistopathologyReportResponseSchema(
                laudo_id=result["laudo_id"], status=result["status"],
                model=ModelVersionSchema(**result["model"]), format=result["format"],
            )
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except AuthorizationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 403)
        except DomainValidationError as exc:
            statuses = {"upload_too_large": 413, "unsupported_image_type": 415,
                        "invalid_image": 422, "image_dimensions_exceeded": 422,
                        "invalid_model_version": 422}
            return self._errorResponse(request, exc.code, exc.message, statuses.get(exc.code, 400))
        except InfrastructureError as exc:
            return self._errorResponse(request, exc.code, exc.message, 500)
        except Exception:
            return self._errorResponse(request, "internal_error", "An unexpected error occurred", 500)

    def _getLaudo(
        self,
        request: Request,
        response: Response,
        laudo_id: UUID,
        authorization: str | None = Header(
            default=None,
            description="Token opaco ou token de desenvolvimento",
        ),
    ) -> HistopathologyReportResponseSchema | JSONResponse:
        try:
            auth_ctx = self._authenticateRequest(request, authorization)
            limited = self._rateLimit(request, auth_ctx, "GET")
            if limited is not None:
                return limited
            http_status, body = self._get_view.get(str(laudo_id), auth_ctx)
            response.status_code = http_status
            return self._mapReportResponse(body)
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except AuthorizationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 403)
        except NotFoundError as exc:
            return self._errorResponse(request, exc.code, exc.message, 404)
        except DomainValidationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 400, exc.details)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _getLaudoStatus(
        self,
        request: Request,
        laudo_id: UUID,
        authorization: str | None = Header(
            default=None,
            description="Token opaco ou token de desenvolvimento",
        ),
    ) -> HistopathologyReportStatusResponseSchema | JSONResponse:
        try:
            auth_ctx = self._authenticateRequest(request, authorization)
            limited = self._rateLimit(request, auth_ctx, "GET")
            if limited is not None:
                return limited
            _http_status, body = self._status_view.get(str(laudo_id), auth_ctx)
            return HistopathologyReportStatusResponseSchema(**body)
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except AuthorizationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 403)
        except NotFoundError as exc:
            return self._errorResponse(request, exc.code, exc.message, 404)
        except DomainValidationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 400, exc.details)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _getPreReportPdf(
        self,
        request: Request,
        laudo_id: UUID,
        authorization: str | None = Header(
            default=None,
            description="Bearer token do proprietário do laudo",
        ),
    ) -> Response:
        try:
            auth_ctx = self._authenticateRequest(request, authorization)
            limited = self._rateLimit(request, auth_ctx, "GET")
            if limited is not None:
                return limited
            result = self._pdf_view.get(str(laudo_id), auth_ctx)
            return Response(
                content=result.content,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="{result.filename}"',
                    "Cache-Control": "no-store",
                },
            )
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except AuthorizationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 403)
        except NotFoundError as exc:
            return self._errorResponse(request, exc.code, exc.message, 404)
        except DomainValidationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 409)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _adminCreateUser(
        self,
        request: Request,
        body: dict,
        admin_login: str | None = Header(default=None, alias="X-Admin-Login"),
        admin_password: str | None = Header(default=None, alias="X-Admin-Password"),
    ):
        try:
            self._authenticateAdmin(admin_login, admin_password)
            return self._admin_controller.createUser(body, actor_user_id=None)
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except DomainValidationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 400, exc.details)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _listModelVersions(
        self,
        request: Request,
        authorization: str | None = Header(default=None, description="Bearer token"),
    ) -> ModelVersionsResponseSchema | JSONResponse:
        try:
            auth_ctx = self._authenticateRequest(request, authorization)
            limited = self._rateLimit(request, auth_ctx, "GET")
            if limited is not None:
                return limited
            _status, body = self._versions_view.get()
            return ModelVersionsResponseSchema(**body)
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except InfrastructureError as exc:
            return self._errorResponse(request, exc.code, exc.message, 503)
        except Exception:
            return self._errorResponse(request, "internal_error", "An unexpected error occurred", 500)

    def _adminListUsers(
        self,
        request: Request,
        admin_login: str | None = Header(default=None, alias="X-Admin-Login"),
        admin_password: str | None = Header(default=None, alias="X-Admin-Password"),
    ):
        try:
            self._authenticateAdmin(admin_login, admin_password)
            return self._admin_controller.listUsers()
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _adminDeleteUser(
        self,
        request: Request,
        user_id: str,
        admin_login: str | None = Header(default=None, alias="X-Admin-Login"),
        admin_password: str | None = Header(default=None, alias="X-Admin-Password"),
    ):
        try:
            self._authenticateAdmin(admin_login, admin_password)
            self._admin_controller.deleteUser(user_id, actor_user_id=None)
            return Response(status_code=204, headers={"Cache-Control": "no-store"})
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except NotFoundError as exc:
            return self._errorResponse(request, exc.code, exc.message, 404)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _adminCreateToken(
        self,
        request: Request,
        body: dict,
        admin_login: str | None = Header(default=None, alias="X-Admin-Login"),
        admin_password: str | None = Header(default=None, alias="X-Admin-Password"),
    ):
        try:
            self._authenticateAdmin(admin_login, admin_password)
            return self._admin_controller.createToken(body, actor_user_id=None)
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except NotFoundError as exc:
            return self._errorResponse(request, exc.code, exc.message, 404)
        except DomainValidationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 400, exc.details)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _adminListTokens(
        self,
        request: Request,
        user_id: str | None = Query(default=None),
        admin_login: str | None = Header(default=None, alias="X-Admin-Login"),
        admin_password: str | None = Header(default=None, alias="X-Admin-Password"),
    ):
        try:
            self._authenticateAdmin(admin_login, admin_password)
            return self._admin_controller.listTokens(user_id=user_id)
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )

    def _adminDeleteToken(
        self,
        request: Request,
        token_id: str,
        admin_login: str | None = Header(default=None, alias="X-Admin-Login"),
        admin_password: str | None = Header(default=None, alias="X-Admin-Password"),
    ):
        try:
            self._authenticateAdmin(admin_login, admin_password)
            self._admin_controller.revokeToken(token_id, actor_user_id=None)
            return Response(status_code=204, headers={"Cache-Control": "no-store"})
        except AuthenticationError as exc:
            return self._errorResponse(request, exc.code, exc.message, 401)
        except Exception:
            return self._errorResponse(
                request, "internal_error", "An unexpected error occurred", 500
            )
