from fastapi import APIRouter, Header, Request, Response
from fastapi.responses import JSONResponse

from src.controllers.RateLimitController import RateLimitController
from src.controllers.WebSessionController import WebSessionController
from src.errors.AuthenticationError import AuthenticationError
from src.errors.AuthorizationError import AuthorizationError
from src.errors.InfrastructureError import InfrastructureError
from src.openapi.PortalLoginRequestSchema import PortalLoginRequestSchema
from src.openapi.PortalSessionResponseSchema import PortalSessionResponseSchema
from src.openapi.ErrorResponseSchema import ErrorResponseSchema
from src.views.HttpContextView import HttpContextView


class PortalSessionView:
    COOKIE_NAME = "histopathology_demo_session"

    def __init__(self, controller: WebSessionController, rate_limit: RateLimitController | None,
                 *, cookie_secure: bool, session_max_age: int = 28800) -> None:
        self._controller = controller
        self._rate_limit = rate_limit
        self._cookie_secure = cookie_secure
        self._session_max_age = session_max_age
        self.router = APIRouter(prefix="/api/portal", tags=["Portal"])
        login_errors = self._responses(401, 403, 429, 500, 503, retry_max=900)
        session_errors = self._responses(401, 429, 500, 503, retry_max=60)
        logout_errors = self._responses(401, 403, 429, 500, 503, retry_max=60)
        self.router.add_api_route(
            "/session", self._login, methods=["POST"],
            response_model=PortalSessionResponseSchema, responses=login_errors,
            summary="Iniciar sessão demonstrativa",
        )
        self.router.add_api_route(
            "/session", self._session, methods=["GET"],
            response_model=PortalSessionResponseSchema, responses=session_errors,
            summary="Consultar e renovar inatividade da sessão",
        )
        self.router.add_api_route(
            "/session", self._logout, methods=["DELETE"], status_code=204,
            response_model=None, responses=logout_errors,
            summary="Revogar sessão demonstrativa",
        )

    @staticmethod
    def _responses(*statuses: int, retry_max: int) -> dict:
        responses = {
            status: {"model": ErrorResponseSchema, "description": "Falha de sessão segura"}
            for status in statuses
        }
        if 429 in responses:
            responses[429]["headers"] = {
                "Retry-After": {
                    "description": "Segundos até a próxima tentativa",
                    "schema": {"type": "integer", "minimum": 1, "maximum": retry_max},
                }
            }
        return responses

    def _error(self, request: Request, code: str, status: int) -> JSONResponse:
        messages = {
            "invalid_credentials": "Invalid credentials", "unauthorized": "Authentication required",
            "invalid_origin": "Origin is not trusted", "csrf_failed": "CSRF validation failed",
            "rate_limit_exceeded": "Request limit exceeded", "rate_limit_unavailable": "Request limit service unavailable",
        }
        response = JSONResponse(status_code=status, content={
            "code": code if code in messages else "internal_error",
            "message": messages.get(code, "An unexpected error occurred"),
            "details": {}, "correlation_id": HttpContextView.correlationId(request),
        })
        response.headers["Cache-Control"] = "no-store"
        return response

    def _limit(self, request: Request, identity: str, operation: str) -> JSONResponse | None:
        if self._rate_limit is None:
            return None
        try:
            retry = self._rate_limit.check(identity, operation)
        except InfrastructureError:
            return self._error(request, "rate_limit_unavailable", 503)
        if retry:
            response = self._error(request, "rate_limit_exceeded", 429)
            response.headers["Retry-After"] = str(max(1, min(900, int(retry))))
            return response
        return None

    @staticmethod
    def _body(result) -> PortalSessionResponseSchema:
        return PortalSessionResponseSchema(
            user={"id": result.auth.owner_id, "name": result.auth.user_name},
            csrf_token=result.csrf_token, expires_at=result.expires_at,
        )

    def _login(self, request: Request, response: Response, body: PortalLoginRequestSchema,
               origin: str | None = Header(default=None)):
        try:
            client = request.client.host if request.client else "unknown"
            for identity, operation in ((client, "LOGIN_IP"), (body.login.casefold(), "LOGIN_ACCOUNT")):
                limited = self._limit(request, identity, operation)
                if limited is not None:
                    return limited
            result = self._controller.login(body.login, body.password, origin)
            response.set_cookie(
                self.COOKIE_NAME, result.session_token, httponly=True, secure=self._cookie_secure,
                samesite="lax", path="/", max_age=self._session_max_age,
            )
            response.headers["Cache-Control"] = "no-store"
            return self._body(result)
        except AuthenticationError as exc:
            return self._error(request, exc.code, 401)
        except AuthorizationError as exc:
            return self._error(request, exc.code, 403)
        except Exception:
            return self._error(request, "internal_error", 500)

    def _session(self, request: Request):
        try:
            limited = self._limit(request, request.cookies.get(self.COOKIE_NAME, "missing"), "SESSION")
            if limited is not None:
                return limited
            result = self._controller.getSession(request.cookies.get(self.COOKIE_NAME))
            response = JSONResponse(self._body(result).model_dump())
            response.headers["Cache-Control"] = "no-store"
            return response
        except AuthenticationError as exc:
            return self._error(request, exc.code, 401)
        except Exception:
            return self._error(request, "internal_error", 500)

    def _logout(self, request: Request, response: Response,
                csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
                origin: str | None = Header(default=None)):
        try:
            session_token = request.cookies.get(self.COOKIE_NAME)
            limited = self._limit(
                request,
                session_token or (request.client.host if request.client else "unknown"),
                "SESSION",
            )
            if limited is not None:
                return limited
            self._controller.logout(session_token, csrf_token, origin)
            response.status_code = 204
            response.delete_cookie(self.COOKIE_NAME, path="/", secure=self._cookie_secure,
                                   httponly=True, samesite="lax")
            response.headers["Cache-Control"] = "no-store"
            return response
        except AuthenticationError as exc:
            return self._error(request, exc.code, 401)
        except AuthorizationError as exc:
            return self._error(request, exc.code, 403)
        except Exception:
            return self._error(request, "internal_error", 500)

