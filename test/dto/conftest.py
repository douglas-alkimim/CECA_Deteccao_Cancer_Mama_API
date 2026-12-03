from datetime import datetime, timezone
from uuid import UUID

import pytest


@pytest.fixture
def textual_payload():
    return {
        "classification": {"id": "a", "label": "Classe A", "binary": "benigno", "confidence": 0.6},
        "classes": [
            {"id": "a", "label": "Classe A", "binary": "benigno"},
            {"id": "b", "label": "Classe B", "binary": "maligno", "description": "Referência sintética."},
        ],
        "class_scores": {"a": 0.6, "b": 0.4},
        "heatmap_features": {"target_class": "a", "status": "unavailable"},
        "llm_version": "v2",
        "prompt_version": "v2",
    }


@pytest.fixture
def provenance():
    return {
        "llm_version": "v2", "prompt_version": "v2",
        "provider_requested": "ollama", "provider_effective": "template",
        "fallback": True, "fallback_reason": "provider_timeout", "config_hash": "a" * 64,
    }


@pytest.fixture
def report_row():
    now = datetime(2026, 10, 29, tzinfo=timezone.utc)
    return {
        "id": UUID("00000000-0000-0000-0000-000000000001"), "owner_id": "synthetic-owner",
        "image_id": 1, "status": "finish", "classification": "cancer", "confidence": 0.982,
        "report": "Texto legado", "heatmap_base64": "aGVhdG1hcA==",
        "payload": {"input_image_base64": "aW1hZ2U="}, "patient_context": None,
        "model_versions": {"pre_diagnosis_version": "v0", "llm_version": "v1"},
        "format": "default", "error_code": None, "error_message": None,
        "created_at": now, "updated_at": now, "finished_at": now,
    }
