"""Synthetic already-loaded bindings shared only by wave 3C tests."""
import copy
import hashlib
import json

from src.drivers.InterInferenceDriver import InterInferenceDriver
from src.drivers.InterTextualReportDriver import InterTextualReportDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


def modelSnapshot(version="synthetic-v1", raw=None):
    classes = [{"id": "a", "label": "A", "binary": "benigno"}, {"id": "b", "label": "B", "binary": "maligno"}]
    effective = {"schema_version": 1, "model_version": version, "architecture": "resnext50_32x4d",
                 "output_type": "one_logit", "positive_class_id": "b", "classes": classes}
    if raw is None:
        raw = json.dumps(effective, indent=2).encode()
    return {"schema_version": 1, "pre_diagnosis_version": version,
        "model_config_hash": hashlib.sha256(raw).hexdigest(),
        "model_effective_config_hash": RegistrySnapshot.hashConfig(effective),
        "checkpoint_hash": hashlib.sha256(b"SYNTHETIC_WEIGHTS_ONLY").hexdigest(),
        "architecture": "resnext50_32x4d", "output_type": "one_logit", "positive_class_id": "b",
        "classes": classes, "heatmap_config": {"feature_schema_version": "v1", "normalization": "min_max_per_image",
            "high_activation_threshold": 0.7, "normalization_epsilon": 1e-12},
        "preprocessing": {"color_space": "RGB", "resize": [224, 224], "interpolation": "bilinear",
            "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]},
        "class_mapping_source": "configuration_unverified", "synthetic": True}


def textualSnapshot(provider="ollama"):
    snapshot = {"prompt_version": "v2", "prompt_hash": hashlib.sha256(b"synthetic prompt").hexdigest(),
        "provider_requested": provider, "model_requested": "synthetic-model", "timeout_seconds": 30.0}
    return {**snapshot, "llm_version": "v2", "config_hash": RegistrySnapshot.hashConfig(snapshot)}


class LoadedInference(InterInferenceDriver):
    def __init__(self, snapshot=None):
        self.snapshot = snapshot or modelSnapshot()
        self.load_count = 1
        self.calls = 0

    def getModelSnapshot(self):
        return copy.deepcopy(self.snapshot)

    def runInference(self, dto):
        self.calls += 1
        return PredictionResultDriverDTO("a", 0.75, None, None, {"synthetic": True},
                                         model_snapshot=copy.deepcopy(self.snapshot))


class LoadedText(InterTextualReportDriver):
    def __init__(self, snapshot=None):
        self.snapshot = snapshot or textualSnapshot()
        self.calls = 0

    def getTextualSnapshot(self):
        return copy.deepcopy(self.snapshot)

    def generateReport(self, dto):
        self.calls += 1
        return TextualReportDriverDTO(report_text="Synthetic allowed text")
