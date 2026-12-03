import time
from contextlib import nullcontext
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from src.controllers.HttpTelemetryController import HttpTelemetryController


class HttpContextView:
    @staticmethod
    def _safeId(value: str | None) -> str:
        try:
            if not isinstance(value, str) or len(value) != 36:
                raise ValueError
            return str(UUID(value))
        except (ValueError, AttributeError):
            return str(uuid4())

    @classmethod
    def correlationId(cls, request: Request) -> str:
        if not getattr(request.state, "correlation_id", None):
            supplied = request.headers.get("X-Correlation-Id")
            # Keep existing client correlation identifiers within the persisted
            # 128-character bound. Printable ASCII avoids controls/header
            # injection and encoding errors; raw values never enter telemetry.
            valid = (isinstance(supplied, str) and 0 < len(supplied) <= 128
                     and bool(supplied.strip()) and all(32 <= ord(char) < 127 for char in supplied))
            request.state.correlation_id = supplied if valid else str(uuid4())
        return request.state.correlation_id

    @classmethod
    def install(cls, app: FastAPI, telemetry: HttpTelemetryController | None = None, tracing=None) -> None:
        def failure(request: Request, status: int, code: str, message: str) -> JSONResponse:
            return JSONResponse(status_code=status, content={"code": code, "message": message,
                                "details": {}, "correlation_id": cls.correlationId(request)})

        @app.exception_handler(RequestValidationError)
        async def invalidPayload(request: Request, _exc: RequestValidationError):
            return failure(request, 422, "invalid_payload", "Invalid request payload")

        @app.exception_handler(HTTPException)
        async def httpFailure(request: Request, exc: HTTPException):
            if exc.status_code == 404:
                return failure(request, 404, "not_found", "Resource not found")
            if exc.status_code == 405:
                return failure(request, 405, "method_not_allowed", "Method not allowed")
            return failure(request, exc.status_code, "invalid_request", "Request could not be completed")

        @app.middleware("http")
        async def httpContext(request: Request, call_next):
            correlation_id = cls.correlationId(request)
            request.state.request_id = cls._safeId(request.headers.get("X-Request-ID"))
            started_at = time.perf_counter()
            if telemetry:
                telemetry.started(correlation_id)
            try:
                with tracing.span("http.request") if tracing else nullcontext(None) as trace_context:
                    request.state.trace_context = trace_context
                    response = await call_next(request)
            except Exception:
                response = failure(request, 500, "internal_error", "An unexpected error occurred")
            response.headers["X-Correlation-Id"] = correlation_id
            response.headers["X-Request-ID"] = request.state.request_id
            if telemetry:
                route = request.scope.get("route")
                endpoint = getattr(route, "path", "unmatched")
                # Path parameters, query strings and unmatched raw paths never
                # become metric labels or log fields.
                telemetry.finished(correlation_id, request.method, endpoint,
                                   response.status_code, (time.perf_counter() - started_at) * 1000)
            return response
