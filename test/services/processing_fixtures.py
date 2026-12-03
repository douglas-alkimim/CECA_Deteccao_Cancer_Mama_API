"""Synthetic DTOs for service tests; no patient or production data."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from src.drivers.ImpleLoadedTextualReportRegistryDriver import ImpleLoadedTextualReportRegistryDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO
from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO


def syntheticSnapshot():
    return {
        "schema_version": 1, "pre_diagnosis_version": "synthetic-v1",
        "model_config_hash": "a" * 64, "model_effective_config_hash": "b" * 64, "checkpoint_hash": "c" * 64,
        "architecture": "convnext_small", "output_type": "class_logits", "positive_class_id": None,
        "classes": [{"id": "a", "label": "Classe A", "binary": "benigno", "description": "PRIVATE_DESCRIPTION_SENTINEL"},
                    {"id": "b", "label": "Classe B", "binary": "maligno"}],
        "heatmap_config": {"feature_schema_version": "v1", "normalization": "min_max_per_image",
                           "high_activation_threshold": .7, "normalization_epsilon": 1e-12},
        "preprocessing": {"color_space": "RGB", "resize": [224, 224], "interpolation": "bilinear",
                          "mean": [.485, .456, .406], "std": [.229, .224, .225]},
        "synthetic": True,
    }


def textualRegistry():
    return ImpleLoadedTextualReportRegistryDriver({
        "v1": ImpleTemplateTextualReportDriver(), "v2": ImpleTemplateTextualReportDriver(),
    })


def reportRow(*, legacy=False, snapshot=True):
    now = datetime.now(timezone.utc)
    model = RegistrySnapshot.legacyModel() if legacy else syntheticSnapshot()
    llm = "v1" if legacy else "v2"
    combined = {**model, "textual_config": textualRegistry().getTextualSnapshot(llm)} if snapshot else None
    return HistopathologyReportRepositoryResultDTO(
        id=uuid4(), owner_id="22222222-2222-4222-8222-222222222222", image_id=1, status="proc", classification=None, confidence=None,
        report=None, heatmap_base64=None, payload={"sentinel": "PRIVATE_PAYLOAD"},
        patient_context={"sentinel": "PRIVATE_CONTEXT"},
        model_versions={"pre_diagnosis_version": model["pre_diagnosis_version"], "llm_version": llm},
        format="default", error_code=None, error_message=None, created_at=now, updated_at=now, finished_at=None,
        model_snapshot=combined, correlation_id="PRIVATE_CORRELATION", attempt_id=uuid4(), attempt_count=1,
        lease_expires_at=now + timedelta(seconds=600),
    )


def leaseFor(row, attempt_count=1):
    return ReportExecutionLeaseDriverDTO(row.id, row.attempt_id, attempt_count, row.lease_expires_at, "synthetic-worker")


def predictionResult():
    return PredictionResultDriverDTO(
        classification="a", confidence=.8, classification_label="Classe A", binary_classification="benigno",
        heatmap_base64="PRIVATE_HEATMAP", input_image_base64="PRIVATE_IMAGE", metadata={"secret": "PRIVATE_METADATA"},
        class_scores={"a": .8, "b": .2}, binary_scores={"benigno": .8, "maligno": .2},
        heatmap_features=HeatmapFeaturesDriverDTO(target_class="a", status="unavailable", synthetic=True).model_dump(),
        model_snapshot=syntheticSnapshot(),
    )
