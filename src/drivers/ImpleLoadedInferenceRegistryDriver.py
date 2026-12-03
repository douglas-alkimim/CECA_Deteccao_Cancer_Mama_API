"""Process-local version selection over already-loaded classifiers."""
import copy
from collections.abc import Mapping

from src.drivers.InterInferenceDriver import InterInferenceDriver
from src.drivers.InterInferenceRegistryDriver import InterInferenceRegistryDriver
from src.drivers.ImpleMockInferenceDriver import ImpleMockInferenceDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot


class ImpleLoadedInferenceRegistryDriver(InterInferenceRegistryDriver):
    def __init__(self, drivers: Mapping[str, InterInferenceDriver]) -> None:
        self._drivers = dict(drivers)
        self._snapshots = {}
        for version, driver in self._drivers.items():
            RegistrySnapshot.version(version)
            if not isinstance(driver, InterInferenceDriver):
                raise ValueError("registry_driver_invalid")
            snapshot = self._readSnapshot(driver)
            if snapshot["pre_diagnosis_version"] != version:
                raise ValueError("model_version_mismatch")
            self._snapshots[version] = snapshot

    @staticmethod
    def _readSnapshot(driver: InterInferenceDriver) -> dict:
        getter = getattr(driver, "getModelSnapshot", None)
        if callable(getter):
            return RegistrySnapshot.model(getter())
        if (type(driver) is ImpleMockInferenceDriver and driver._model_version == "v0"
                and driver._prediction is None):
            return RegistrySnapshot.legacyModel()
        raise ValueError("model_snapshot_unavailable")

    def getModelSnapshot(self, version: str) -> dict:
        if version not in self._drivers:
            raise ValueError("invalid_model_version")
        if self._readSnapshot(self._drivers[version]) != self._snapshots[version]:
            raise ValueError("model_snapshot_mismatch")
        return copy.deepcopy(self._snapshots[version])

    def resolveInferenceDriver(self, version: str, model_snapshot: dict | None) -> InterInferenceDriver:
        loaded = self.getModelSnapshot(version)
        if model_snapshot is None:
            if loaded != RegistrySnapshot.legacyModel():
                raise ValueError("model_snapshot_required")
        else:
            requested = dict(model_snapshot)
            requested.pop("textual_config", None)
            if requested != loaded:
                raise ValueError("model_snapshot_mismatch")
        return self._drivers[version]
