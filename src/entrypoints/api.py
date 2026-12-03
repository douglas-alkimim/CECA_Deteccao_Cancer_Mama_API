"""Bootstrap e injeção de dependências — Histopathology AI Backend."""
from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from celery import Celery
from src.config.AppSettings import AppSettings
from src.controllers.CreateHistopathologyReportController import (
    CreateHistopathologyReportController,
)
from src.controllers.AdminUserManagementController import (
    AdminUserManagementController,
)
from src.controllers.GetHistopathologyReportController import (
    GetHistopathologyReportController,
)
from src.controllers.GetHistopathologyReportStatusController import (
    GetHistopathologyReportStatusController,
)
from src.controllers.GetPreReportPdfController import GetPreReportPdfController
from src.controllers.AuthenticateController import AuthenticateController
from src.controllers.HealthController import HealthController
from src.controllers.HttpTelemetryController import HttpTelemetryController
from src.controllers.RateLimitController import RateLimitController
from src.drivers.ImpleCeleryQueueDriver import ImpleCeleryQueueDriver
from src.drivers.ImpleCeleryMaintenanceQueueDriver import ImpleCeleryMaintenanceQueueDriver
from src.drivers.ImpleDevAuthDriver import ImpleDevAuthDriver
from src.drivers.ImplePostgresHistopathologyReportDriver import (
    ImplePostgresHistopathologyReportDriver,
)
from src.drivers.ImpleReportLabPreReportPdfDriver import ImpleReportLabPreReportPdfDriver
from src.drivers.ImplePostgresModelVersionRegistryDriver import ImplePostgresModelVersionRegistryDriver
from src.drivers.ImpleDependencyHealthDriver import ImpleDependencyHealthDriver
from src.drivers.ImpleRedisRateLimitDriver import ImpleRedisRateLimitDriver
from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
from src.drivers.ImplePostgresImageStorageDriver import ImplePostgresImageStorageDriver
from src.services.AuthenticateService import AuthenticateService
from src.services.DependencyHealthService import DependencyHealthService
from src.services.WorkerReadinessService import WorkerReadinessService
from src.services.RateLimitService import RateLimitService
from src.services.HttpTelemetryService import HttpTelemetryService
from src.services.CreateHistopathologyReportService import (
    CreateHistopathologyReportService,
)
from src.services.AdminUserManagementService import AdminUserManagementService
from src.services.GetHistopathologyReportService import GetHistopathologyReportService
from src.services.GetHistopathologyReportStatusService import (
    GetHistopathologyReportStatusService,
)
from src.services.GetPreReportPdfService import GetPreReportPdfService
from src.views.ApiRouterView import ApiRouterView
from src.views.CreateHistopathologyReportView import CreateHistopathologyReportView
from src.views.GetHistopathologyReportStatusView import GetHistopathologyReportStatusView
from src.views.GetHistopathologyReportView import GetHistopathologyReportView
from src.views.GetPreReportPdfView import GetPreReportPdfView
from src.views.HealthView import HealthView
from src.views.HttpContextView import HttpContextView
from src.drivers.ImpleJsonTracingDriver import ImpleJsonTracingDriver
from src.services.TracingService import TracingService
from src.controllers.TracingController import TracingController
from src.config.CompositeBundleLoader import CompositeBundleLoader
from src.controllers.ListModelVersionsController import ListModelVersionsController
from src.services.ListModelVersionsService import ListModelVersionsService
from src.views.ListModelVersionsView import ListModelVersionsView
from src.drivers.ImpleArgon2PasswordHashDriver import ImpleArgon2PasswordHashDriver
from src.drivers.ImplePillowImageNormalizationDriver import ImplePillowImageNormalizationDriver
from src.drivers.ImplePostgresWebSessionDriver import ImplePostgresWebSessionDriver
from src.services.WebSessionService import WebSessionService
from src.services.ImageNormalizationService import ImageNormalizationService
from src.services.PublishDemoCleanupService import PublishDemoCleanupService
from src.controllers.WebSessionController import WebSessionController
from src.controllers.CreateUploadedHistopathologyReportController import CreateUploadedHistopathologyReportController
from src.views.PortalSessionView import PortalSessionView
from src.views.UploadHistopathologyReportView import UploadHistopathologyReportView
from src.views.DemoPortalView import DemoPortalView


def buildApp() -> FastAPI:
    # Uvicorn's default access formatter writes raw paths and query strings.
    # Structured HTTP telemetry records only normalized routes instead.
    logging.getLogger("uvicorn.access").disabled = True
    settings = AppSettings()
    report_driver = ImplePostgresHistopathologyReportDriver(
        settings.database_url,
        token_pepper=settings.token_pepper,
    )
    celery_app = Celery("histopathology_api", broker=settings.celery_broker_url)
    celery_app.conf.update(task_default_queue="histopathology",
                           task_routes={
                               "process_histopathology_report": {"queue": "histopathology"},
                               "cleanup_demo_session": {"queue": "maintenance"},
                           })
    queue_driver = ImpleCeleryQueueDriver(celery_app)
    auth_driver = ImpleDevAuthDriver(
        report_driver=report_driver,
        dev_token=settings.auth_dev_token,
        dev_owner_id=settings.auth_dev_owner_id,
    )

    registry_driver = ImplePostgresModelVersionRegistryDriver(
        settings.database_url, heartbeat_ttl_seconds=settings.worker_heartbeat_ttl_seconds,
    )
    image_driver = ImplePostgresImageStorageDriver(settings.database_url)
    configured_versions = [config["model_version"] for config in settings.loadModelConfigs()]
    bundle_root = getattr(settings, "model_bundle_root", None)
    active_metadata = (CompositeBundleLoader.loadActiveMetadata(bundle_root)
                       if bundle_root else None)
    if active_metadata is not None:
        configured_versions.append(active_metadata["marker"]["model_version"])
    telemetry_driver = ImpleJsonTelemetryDriver(environment=settings.app_env, service="api",
        allowed_versions=("v0", "v1", "v2", *configured_versions))
    tracing = TracingService(ImpleJsonTracingDriver())
    create_service = CreateHistopathologyReportService(
        report_driver, queue_driver, image_driver, registry_driver, telemetry_driver=telemetry_driver, tracing=tracing,
    )
    get_service = GetHistopathologyReportService(report_driver)
    status_service = GetHistopathologyReportStatusService(report_driver)
    pdf_service = GetPreReportPdfService(
        report_driver, ImpleReportLabPreReportPdfDriver()
    )
    admin_service = AdminUserManagementService(report_driver)

    create_controller = CreateHistopathologyReportController(create_service, tracing=tracing)
    get_controller = GetHistopathologyReportController(get_service)
    status_controller = GetHistopathologyReportStatusController(status_service)
    pdf_controller = GetPreReportPdfController(pdf_service)
    admin_controller = AdminUserManagementController(admin_service)

    create_view = CreateHistopathologyReportView(create_controller)
    get_view = GetHistopathologyReportView(get_controller)
    status_view = GetHistopathologyReportStatusView(status_controller)
    pdf_view = GetPreReportPdfView(pdf_controller)
    dependency_driver = ImpleDependencyHealthDriver(settings.database_url, settings.redis_url)
    rate_limit_driver = ImpleRedisRateLimitDriver(settings.redis_url)
    web_session_driver = None
    web_session_controller = None
    portal_session_view = None
    upload_view = None
    if getattr(settings, "portal_enabled", False):
        web_session_driver = ImplePostgresWebSessionDriver(settings.database_url)
        web_session_service = WebSessionService(
            web_session_driver, ImpleArgon2PasswordHashDriver(),
            session_pepper=settings.session_token_pepper,
            trusted_origins=settings.portal_trusted_origins,
            absolute_seconds=settings.portal_session_absolute_seconds,
            idle_seconds=settings.portal_session_idle_seconds,
        )
        cleanup_publisher = None
        if getattr(settings, "demo_cleanup_enabled", True):
            cleanup_publisher = PublishDemoCleanupService(
                ImpleCeleryMaintenanceQueueDriver(celery_app), telemetry_driver
            )
        web_session_controller = WebSessionController(web_session_service, cleanup_publisher)
        normalization_service = ImageNormalizationService(
            ImplePillowImageNormalizationDriver(), max_bytes=settings.upload_max_bytes,
            max_pixels=settings.upload_max_pixels, max_dimension=settings.upload_max_dimension,
        )
        upload_view = UploadHistopathologyReportView(
            CreateUploadedHistopathologyReportController(normalization_service, create_service)
        )
    combinations = [("v0", "v1"), *[
        (version, profile)
        for version in dict.fromkeys(configured_versions)
        for profile in ("v1", "v2", "v3")
    ]]
    health_view = HealthView(HealthController(DependencyHealthService(dependency_driver),
                                           WorkerReadinessService(registry_driver, combinations)))
    auth_controller = AuthenticateController(AuthenticateService(auth_driver))
    rate_limit_controller = RateLimitController(RateLimitService(rate_limit_driver))
    if web_session_controller is not None:
        portal_session_view = PortalSessionView(
            web_session_controller, rate_limit_controller,
            cookie_secure=settings.portal_cookie_secure,
            session_max_age=settings.portal_session_absolute_seconds,
        )
    versions_view = ListModelVersionsView(ListModelVersionsController(
        ListModelVersionsService(registry_driver, configured_versions=configured_versions,
                                 active_metadata=active_metadata)
    ))
    http_telemetry = HttpTelemetryController(HttpTelemetryService(telemetry_driver))

    api_router_view = ApiRouterView(
        auth_controller,
        create_view,
        get_view,
        status_view,
        pdf_view,
        admin_controller,
        settings.admin_login,
        settings.admin_password,
        rate_limit_controller=rate_limit_controller,
        versions_view=versions_view,
        web_session_controller=web_session_controller,
        upload_view=upload_view,
    )

    @asynccontextmanager
    async def lifespan(_app):
        try:
            yield
        finally:
            dependency_driver.close()
            rate_limit_driver.close()
            if web_session_driver is not None:
                web_session_driver.close()
            registry_driver.close()
            celery_app.close()

    app = FastAPI(
        title="Histopathology AI Backend",
        version="0.1.0",
        description="Backend de inferência histopatológica assíncrona",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Correlation-Id", "X-Request-ID", "Retry-After"],
    )

    HttpContextView.install(app, http_telemetry, TracingController(tracing))

    @app.get("/live", tags=["Health"])
    def live():
        return health_view.live()

    @app.get("/ready", tags=["Health"], responses={503: {"description": "Dependencies unavailable"}})
    def ready(response: Response):
        return health_view.ready(response)

    @app.get("/health", tags=["Health"], responses={503: {"description": "Dependencies unavailable"}})
    def health(response: Response):
        return health_view.ready(response)

    app.include_router(api_router_view.router)
    if portal_session_view is not None:
        app.include_router(portal_session_view.router)
        app.include_router(DemoPortalView().router)
    return app


app = buildApp()
