from datetime import UTC, datetime

from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO
from src.services.ListModelVersionsService import ListModelVersionsService


class Registry:
    def __init__(self, snapshots):
        self.snapshots = snapshots

    def findModelVersion(self, dto):
        snapshot = self.snapshots.get((dto.type, dto.version))
        if snapshot is None:
            return None
        return ModelVersionRegistrationDriverDTO(
            dto.version, dto.type, "test", model_snapshot=snapshot,
            config_hash="0" * 64, worker_id="worker-1", heartbeat_at=datetime.now(UTC),
        )


def test_reconciles_public_bundle_with_live_worker_snapshot():
    marker = {
        "bundle_id": "breakhis-three-model-v3-20261129",
        "model_version": "breakhis-three-model-v3", "manifest_sha256": "a" * 64,
    }
    public = {"components": [{"role": role} for role in ("binary", "benign_branch", "malignant_branch")]}
    snapshot = {"schema_version": 2, "bundle_id": marker["bundle_id"],
                "bundle_manifest_sha256": marker["manifest_sha256"]}
    registry = Registry({("classification", marker["model_version"]): snapshot})
    result = ListModelVersionsService(
        registry, configured_versions=[], active_metadata={"marker": marker, "registry": public}
    ).listVersions()
    composite = next(item for item in result["pre_diagnosis_versions"] if item["version"] == marker["model_version"])
    assert result["active_pre_diagnosis_version"] == marker["model_version"]
    assert composite["available"] is True
    assert composite["roles"] == ["binary", "benign_branch", "malignant_branch"]
    assert "checkpoint_sha256" not in composite


def test_marks_bundle_unavailable_when_worker_snapshot_differs():
    marker = {"bundle_id": "bundle-a", "model_version": "model-a", "manifest_sha256": "a" * 64}
    public = {"components": [{"role": role} for role in ("binary", "benign_branch", "malignant_branch")]}
    registry = Registry({("classification", "model-a"): {
        "schema_version": 2, "bundle_id": "bundle-b", "bundle_manifest_sha256": "a" * 64,
    }})
    result = ListModelVersionsService(
        registry, configured_versions=[], active_metadata={"marker": marker, "registry": public}
    ).listVersions()
    assert result["pre_diagnosis_versions"][-1]["available"] is False
