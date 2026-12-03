import copy
import base64
import logging
import uuid
from contextlib import nullcontext

from src.dto.CreateHistopathologyReportResponseServiceDTO import (
    CreateHistopathologyReportResponseServiceDTO,
)
from src.dto.CreateHistopathologyReportServiceDTO import (
    CreateHistopathologyReportServiceDTO,
)
from src.dto.InsertHistopathologyReportRepositoryDTO import (
    InsertHistopathologyReportRepositoryDTO,
)
from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.dto.ResolveImagePathDriverDTO import ResolveImagePathDriverDTO
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO
from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.drivers.InterQueueDriver import InterQueueDriver
from src.drivers.InterImageStorageDriver import InterImageStorageDriver
from src.drivers.InterModelVersionRegistryDriver import InterModelVersionRegistryDriver
from src.drivers.InterTelemetryDriver import InterTelemetryDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError
from src.errors.NotFoundError import NotFoundError
from src.models.HistopathologyReportModel import HistopathologyReportModel


class CreateHistopathologyReportService:
    def __init__(
        self,
        report_driver: InterHistopathologyReportDriver,
        queue_driver: InterQueueDriver,
        image_driver: InterImageStorageDriver,
        registry_driver: InterModelVersionRegistryDriver,
        *, telemetry_driver: InterTelemetryDriver | None = None, tracing=None,
    ) -> None:
        self._report_driver = report_driver
        self._queue_driver = queue_driver
        self._image_driver = image_driver
        self._registry_driver = registry_driver
        self._telemetry = telemetry_driver
        self._tracing = tracing

    def _span(self, name, *, parent=None):
        return self._tracing.span(name, parent=parent) if self._tracing else nullcontext(None)

    @staticmethod
    def _opaque(value):
        try:
            return str(value) if str(uuid.UUID(str(value))) == str(value) else None
        except (ValueError, TypeError, AttributeError):
            return None

    def _event(self, event, laudo_id, dto, **fields):
        if self._telemetry is None:
            return
        try:
            self._telemetry.recordEvent(TelemetryEventDriverDTO(
                event=event, laudo_id=str(laudo_id), actor_id=self._opaque(dto.owner_id),
                correlation_id=self._opaque(getattr(dto, "correlation_id", None)), **fields))
        except Exception:
            pass

    def _created(self, laudo_id, dto):
        versions = {}
        for field, value in (("model_version", dto.pre_diagnosis_version), ("llm_version", dto.llm_version)):
            try:
                RegistrySnapshot.version(value)
                RegistrySnapshot._safeData(value)
                versions[field] = value
            except ValueError:
                pass
        self._event("laudo.created", laudo_id, dto, **versions)
        if self._telemetry is not None:
            try:
                self._telemetry.observeMetric(TelemetryMetricDriverDTO(name="reports_created_total", value=1.0))
            except Exception:
                pass

    def createReport(
        self, dto: CreateHistopathologyReportServiceDTO
    ) -> CreateHistopathologyReportResponseServiceDTO:
        with self._span("report.create.service", parent=dto.trace_context) as trace_context:
            return self._createReport(dto, trace_context)

    def _createReport(self, dto, trace_context):
        if dto.image_source == "remote_image_id":
            if (type(dto.image_id) is not int or dto.image_id <= 0
                    or dto.web_session_id is not None):
                raise DomainValidationError("invalid_payload", "image_id must be a positive integer")
        elif dto.image_source == "uploaded_image":
            if dto.image_id is not None or not isinstance(dto.payload, dict):
                raise DomainValidationError("invalid_payload", "Exactly one image source is required")
            encoded = dto.payload.get("input_image_base64")
            try:
                if not isinstance(encoded, str) or not base64.b64decode(encoded, validate=True):
                    raise ValueError()
            except (ValueError, TypeError):
                raise DomainValidationError("invalid_payload", "Uploaded image is missing") from None
            if dto.web_session_id is not None:
                try:
                    if str(uuid.UUID(dto.web_session_id)) != dto.web_session_id:
                        raise ValueError()
                except (ValueError, TypeError, AttributeError):
                    raise DomainValidationError(
                        "invalid_payload", "Invalid web session association"
                    ) from None
        else:
            raise DomainValidationError("invalid_payload", "Invalid image source")
        with self._span("report.create.registry"):
            snapshot = self._resolveSnapshot(dto)
        if dto.image_source == "remote_image_id":
            try:
                with self._span("report.create.image"):
                    image = self._image_driver.resolveImagePath(
                        ResolveImagePathDriverDTO(owner_id=dto.owner_id, image_id=dto.image_id)
                    )
            except Exception:
                raise InfrastructureError("image_source_unavailable", "Image source is unavailable") from None
            if image.source_status == "missing":
                raise NotFoundError("image_not_found", "Image not found")
            if image.source_status != "available" or not image.exists:
                raise InfrastructureError("image_source_unavailable", "Image source is unavailable")

        laudo_id = uuid.uuid4()
        model_versions = {
            "llm_version": dto.llm_version,
            "pre_diagnosis_version": dto.pre_diagnosis_version,
        }
        payload = copy.deepcopy(dto.payload)
        payload.pop("_trace_context", None)
        if trace_context is not None:
            payload["_trace_context"] = {"trace_id": trace_context.trace_id, "span_id": trace_context.span_id}
        report_model = HistopathologyReportModel(
            id=laudo_id,
            owner_id=dto.owner_id,
            image_id=dto.image_id,
            image_source=dto.image_source,
            web_session_id=dto.web_session_id,
            status="proc",
            payload=payload,
            patient_context=dto.patient_context,
            model_versions=model_versions,
            format=dto.format,
        )

        insert_dto = InsertHistopathologyReportRepositoryDTO(
            id=report_model.id,
            owner_id=report_model.owner_id,
            image_id=report_model.image_id,
            image_source=report_model.image_source,
            status=report_model.status,
            payload=report_model.payload,
            patient_context=report_model.patient_context,
            model_versions=report_model.model_versions,
            format=report_model.format,
            model_snapshot=snapshot,
            correlation_id=getattr(dto, "correlation_id", None),
            web_session_id=report_model.web_session_id,
        )
        try:
            with self._span("report.create.persist"):
                self._report_driver.insertReport(insert_dto)
        except Exception:
            raise InfrastructureError("report_creation_failed", "Failed to create report") from None
        self._created(laudo_id, dto)
        try:
            with self._span("report.create.publish"):
                self._queue_driver.publishProcessReportJob(
                    ProcessHistopathologyReportJobDTO(laudo_id=str(laudo_id))
                )
        except Exception:
            try:
                with self._span("report.create.fail_publication"):
                    failed = self._report_driver.failReportPublication(laudo_id)
            except Exception:
                failed = False
            if failed is not True:
                logging.getLogger(__name__).error("queue_publish_failure_persistence_failed")
            self._event("queue.publish_failed", laudo_id, dto, error_code="queue_publish_failed")
            raise InfrastructureError(
                "queue_publish_failed", "Failed to publish async job"
            ) from None

        # The broker may already have delivered the job. A failed/ambiguous
        # confirmation must never invoke failReportPublication: its transaction
        # could have committed before the connection failed.
        try:
            with self._span("report.create.confirm"):
                confirmed = self._report_driver.confirmReportPublication(laudo_id)
        except Exception:
            confirmed = False
        if confirmed is not True:
            logging.getLogger(__name__).error("queue_publish_confirmation_failed")
            self._event("queue.publish_failed", laudo_id, dto, error_code="queue_publish_failed")
            raise InfrastructureError(
                "queue_publish_failed", "Failed to confirm async job publication"
            ) from None

        return CreateHistopathologyReportResponseServiceDTO(
            laudo_id=str(laudo_id),
            status="proc",
            model_versions=model_versions,
            format=dto.format,
        )

    def _resolveSnapshot(self, dto: CreateHistopathologyReportServiceDTO) -> dict:
        try:
            RegistrySnapshot.version(dto.pre_diagnosis_version)
            RegistrySnapshot.version(dto.llm_version)
        except ValueError:
            raise DomainValidationError("invalid_model_version", "Invalid model version") from None
        try:
            bindings = self._registry_driver.findCompatibleWorker([
                ModelVersionExistsDriverDTO(version=dto.pre_diagnosis_version, type="classification"),
                ModelVersionExistsDriverDTO(version=dto.llm_version, type="llm"),
            ])
        except Exception:
            raise InfrastructureError("model_registry_unavailable", "Model registry is unavailable") from None
        try:
            if not bindings or len(bindings) != 2:
                raise ValueError()
            by_type = {binding.type: binding for binding in bindings}
            model, textual = by_type["classification"], by_type["llm"]
            if (model.version != dto.pre_diagnosis_version or textual.version != dto.llm_version
                    or not model.is_active or not textual.is_active
                    or not model.worker_id or model.worker_id != textual.worker_id
                    or model.heartbeat_at is None or textual.heartbeat_at is None):
                raise ValueError()
            snapshot = RegistrySnapshot.model(model.model_snapshot)
            text_snapshot = RegistrySnapshot.textual(textual.model_snapshot)
            supports_structured_text = bool(
                snapshot.get("classes")
                or (snapshot.get("schema_version") == 2 and snapshot.get("components"))
            )
            if (snapshot["pre_diagnosis_version"] != dto.pre_diagnosis_version
                    or text_snapshot["llm_version"] != dto.llm_version
                    or (dto.llm_version == "v2" and not supports_structured_text)):
                raise ValueError()
            snapshot["textual_config"] = copy.deepcopy(text_snapshot)
            return snapshot
        except (ValueError, KeyError, TypeError, AttributeError):
            raise DomainValidationError("invalid_model_version", "Requested model combination is unavailable") from None
