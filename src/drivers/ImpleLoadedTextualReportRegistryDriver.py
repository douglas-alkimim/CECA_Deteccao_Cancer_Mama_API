"""Freeze actual loaded textual configuration, without exposing private endpoints.

The shipped textual drivers predate a snapshot getter. Their already-validated
configuration is read here, once at composition and again before resolution;
credentials/auth locations are never read. A custom adapter may expose a safe
getTextualSnapshot() getter. No provider calls or fallback occur during lookup.
"""
import copy
import hashlib
from collections.abc import Mapping

from src.config.PromptConfig import PromptConfig
from src.drivers.InterTextualReportDriver import InterTextualReportDriver
from src.drivers.InterTextualReportRegistryDriver import InterTextualReportRegistryDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.drivers.ImpleOllamaTextualReportDriver import ImpleOllamaTextualReportDriver
from src.drivers.ImpleGeminiTextualReportDriver import ImpleGeminiTextualReportDriver
from src.drivers.ImpleCodexTextualReportDriver import ImpleCodexTextualReportDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot


class ImpleLoadedTextualReportRegistryDriver(InterTextualReportRegistryDriver):
    def __init__(self, drivers: Mapping[str, InterTextualReportDriver]) -> None:
        self._drivers = dict(drivers)
        self._snapshots = {}
        for version, driver in self._drivers.items():
            if not isinstance(driver, InterTextualReportDriver):
                raise ValueError("registry_driver_invalid")
            self._snapshots[version] = self._readSnapshot(version, driver)

    @staticmethod
    def _readSnapshot(version: str, driver: InterTextualReportDriver) -> dict:
        getter = getattr(driver, "getTextualSnapshot", None)
        if callable(getter):
            snapshot = RegistrySnapshot.textual(getter())
            if snapshot["llm_version"] != version:
                raise ValueError("textual_profile_mismatch")
            return snapshot
        if version == "v1" and type(driver) is ImpleTemplateTextualReportDriver:
            prompt_hash = hashlib.sha256(driver._LEGACY_TEMPLATE.encode("utf-8")).hexdigest()
            config = dict(prompt_version="v1", prompt_hash=prompt_hash, provider_requested="template", model_requested="template-v1")
        elif version == "v2" and type(driver) in {ImpleOllamaTextualReportDriver, ImpleGeminiTextualReportDriver}:
            config = copy.deepcopy(driver._snapshot)
            config_hash = config.pop("config_hash")
            if config_hash != RegistrySnapshot.hashConfig(config):
                raise ValueError("textual_config_snapshot_mismatch")
            if (config.get("model_requested") != driver._model
                    or config.get("prompt_hash") != driver._template.prompt_hash
                    or config.get("prompt_version") != driver._template.prompt_version
                    or config.get("timeout_seconds") != driver._template.timeout_seconds):
                raise ValueError("textual_config_snapshot_mismatch")
            endpoint = config.get("base_url", "https://generativelanguage.googleapis.com/v1beta")
            if endpoint.rstrip("/") != driver._base_url:
                raise ValueError("textual_config_snapshot_mismatch")
        elif version in {"v2", "v3"} and type(driver) is ImpleTemplateTextualReportDriver:
            config = dict(prompt_version=driver.prompt_version, prompt_hash=driver.prompt_hash,
                provider_requested="template", timeout_seconds=driver.timeout_seconds, model_requested=None)
        elif version == "v2" and type(driver) is ImpleCodexTextualReportDriver:
            config = dict(prompt_version=driver._prompt_version,
                prompt_hash=PromptConfig().getPromptHash(driver._prompt_version),
                provider_requested="codex", timeout_seconds=driver._timeout_seconds,
                model_requested=driver.MODEL, reasoning_effort=driver.REASONING_EFFORT)
        else:
            raise ValueError("textual_profile_mismatch")
        config_hash = RegistrySnapshot.hashConfig(config)
        config.pop("base_url", None)
        config.update(llm_version=version, config_hash=config_hash)
        return RegistrySnapshot.textual(config)

    def getTextualSnapshot(self, llm_version: str) -> dict:
        if llm_version not in self._drivers:
            raise ValueError("invalid_llm_version")
        if self._readSnapshot(llm_version, self._drivers[llm_version]) != self._snapshots[llm_version]:
            raise ValueError("textual_config_snapshot_mismatch")
        return copy.deepcopy(self._snapshots[llm_version])

    def resolveTextualReportDriver(self, llm_version: str, model_snapshot: dict | None) -> InterTextualReportDriver:
        loaded = self.getTextualSnapshot(llm_version)
        if model_snapshot is None:
            if llm_version != "v1":
                raise ValueError("textual_snapshot_required")
        elif model_snapshot.get("textual_config", model_snapshot) != loaded:
            raise ValueError("textual_config_snapshot_mismatch")
        return self._drivers[llm_version]
