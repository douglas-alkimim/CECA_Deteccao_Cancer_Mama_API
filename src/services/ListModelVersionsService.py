"""Project safe, live model-version metadata without exposing snapshots or paths."""

from __future__ import annotations

from src.drivers.InterModelVersionRegistryDriver import InterModelVersionRegistryDriver
from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
from src.errors.InfrastructureError import InfrastructureError


class ListModelVersionsService:
    def __init__(self, registry: InterModelVersionRegistryDriver, *, configured_versions: list[str],
                 active_metadata: dict | None = None) -> None:
        self._registry = registry
        self._configured = list(dict.fromkeys(("v0", *configured_versions)))
        self._active = active_metadata

    def _binding(self, version: str, kind: str):
        try:
            return self._registry.findModelVersion(ModelVersionExistsDriverDTO(version=version, type=kind))
        except Exception:
            raise InfrastructureError("model_registry_unavailable", "Model registry is unavailable") from None

    def listVersions(self) -> dict:
        composite_version = None
        if self._active is not None:
            composite_version = self._active["marker"]["model_version"]
        versions = list(self._configured)
        if composite_version and composite_version not in versions:
            versions.append(composite_version)
        classifiers = []
        for version in versions:
            binding = self._binding(version, "classification")
            available = bool(binding and binding.is_active and binding.worker_id and binding.heartbeat_at)
            entry = {
                "version": version, "bundle_id": None, "research_only": version != "v0",
                "available": available, "roles": ["classifier"],
                "limitations": (["Saída sintética legada; não representa o bundle BreaKHis."]
                                if version == "v0" else ["Versão monomodelo legada."]),
            }
            if version == composite_version:
                marker, public = self._active["marker"], self._active["registry"]
                snapshot = binding.model_snapshot if binding else None
                consistent = bool(
                    isinstance(snapshot, dict) and snapshot.get("schema_version") == 2
                    and snapshot.get("bundle_id") == marker["bundle_id"]
                    and snapshot.get("bundle_manifest_sha256") == marker["manifest_sha256"]
                )
                entry.update(
                    bundle_id=marker["bundle_id"], research_only=True,
                    available=available and consistent,
                    roles=[item["role"] for item in public["components"]],
                    limitations=[
                        "Uso exclusivo em pesquisa; não substitui avaliação profissional.",
                        "Checkpoint sem licença declarada; não redistribuir fora do escopo autorizado.",
                    ],
                )
            classifiers.append(entry)
        llm_versions = []
        for version in ("v1", "v2"):
            binding = self._binding(version, "llm")
            llm_versions.append({
                "version": version,
                "available": bool(binding and binding.is_active and binding.worker_id and binding.heartbeat_at),
            })
        return {
            "active_pre_diagnosis_version": composite_version or "v0",
            "pre_diagnosis_versions": classifiers,
            "llm_versions": llm_versions,
        }
