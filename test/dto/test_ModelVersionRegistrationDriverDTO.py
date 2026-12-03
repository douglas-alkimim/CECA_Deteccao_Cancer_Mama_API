from dataclasses import asdict
from datetime import datetime, timezone
import pytest

from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO


def test_version_record_carries_snapshot_hash_and_worker_availability():
    dto = ModelVersionRegistrationDriverDTO(
        "synthetic-v1", "classification", "Synthetic model", model_snapshot={"checkpoint_hash": "b" * 64},
        config_hash="a" * 64, worker_id="synthetic-worker", heartbeat_at=datetime.now(timezone.utc),
    )
    assert asdict(dto)["model_snapshot"]["checkpoint_hash"] == "b" * 64
    assert dto.is_active is True and dto.heartbeat_at.tzinfo is not None
    assert "weights_path" not in asdict(dto)


def test_registry_record_rejects_unknown_type_and_invalid_hash():
    with pytest.raises(ValueError):
        ModelVersionRegistrationDriverDTO("synthetic-v1", "unknown", "Synthetic")
    with pytest.raises(ValueError):
        ModelVersionRegistrationDriverDTO("synthetic-v1", "classification", "Synthetic", config_hash="not-a-hash")
