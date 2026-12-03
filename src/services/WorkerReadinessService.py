from src.drivers.InterModelVersionRegistryDriver import InterModelVersionRegistryDriver
from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO


class WorkerReadinessService:
    def __init__(self, registry: InterModelVersionRegistryDriver, combinations: list[tuple[str, str]]) -> None:
        self._registry = registry
        self._combinations = tuple(combinations)

    def check(self) -> bool:
        if not self._combinations:
            return False
        try:
            for model_version, llm_version in self._combinations:
                requested = [ModelVersionExistsDriverDTO(model_version, "classification"),
                             ModelVersionExistsDriverDTO(llm_version, "llm")]
                bindings = self._registry.findCompatibleWorker(requested)
                if not bindings or len(bindings) != 2:
                    return False
                if {(item.version, item.type) for item in bindings} != {(item.version, item.type) for item in requested}:
                    return False
                # Freshness and current hashes are atomically checked by the
                # registry with DB time. Missing timestamps are never readiness.
                if (not bindings[0].worker_id or len({item.worker_id for item in bindings}) != 1
                        or any(not item.is_active or item.heartbeat_at is None or not item.config_hash
                               or not item.model_snapshot for item in bindings)):
                    return False
            return True
        except Exception:
            return False
