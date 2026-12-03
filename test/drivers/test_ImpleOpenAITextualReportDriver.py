import json
from types import SimpleNamespace

import pytest

import src.drivers.ImpleOpenAITextualReportDriver as openai_module
from src.config.AppSettings import AppSettings
from src.drivers.ImpleOpenAITextualReportDriver import ImpleOpenAITextualReportDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO


def _input():
    base = {
        "feature_schema_version": "v3", "model_version": "breakhis-three-model-v3",
        "bundle_id": "breakhis-three-model-v3-20261202", "checkpoint_sha256": "a" * 64,
        "method": "grad_cam", "normalization": "min_max_per_image", "status": "available",
        "high_activation_threshold": 0.7, "high_activation_fraction": 0.2,
        "quadrant_activation_share": {"upper_left": 0.25, "upper_right": 0.25,
                                      "lower_left": 0.25, "lower_right": 0.25},
        "dominant_region_share": 0.4, "synthetic": False,
    }
    return GenerateTextualReportDriverDTO(
        classification={"id": "PC", "label": "Carcinoma papilar", "binary": "maligno", "confidence": 0.7},
        classes=[
            {"id": "DC", "label": "Carcinoma ductal", "binary": "maligno"},
            {"id": "MC", "label": "Carcinoma mucinoso", "binary": "maligno"},
            {"id": "PC", "label": "Carcinoma papilar", "binary": "maligno"},
            {"id": "desconhecido", "label": "Subtipo não coberto pelo ramo maligno", "binary": "maligno"},
        ],
        class_scores={"DC": 0.1, "MC": 0.1, "PC": 0.7, "desconhecido": 0.1},
        heatmap_features={**base, "stage": "branch", "component_role": "malignant_branch",
                          "target_class": "PC", "dominant_region": "center"},
        route="maligno", binary_scores={"benigno": 0.1, "maligno": 0.9},
        binary_heatmap_features={**base, "stage": "binary", "component_role": "binary",
                                 "target_class": "maligno", "dominant_region": "upper_right"},
        llm_version="v3", prompt_version="v3",
    )


class _FakeCompletions:
    def __init__(self, owner):
        self.owner = owner

    def create(self, **kwargs):
        self.owner.request = kwargs
        if self.owner.error is not None:
            raise self.owner.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.owner.body))])


class _FakeOpenAI:
    instances = []
    body = ""
    error = None

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.body = type(self).body
        self.error = type(self).error
        self.request = None
        self.chat = SimpleNamespace(completions=_FakeCompletions(self))
        type(self).instances.append(self)

    def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def fakeSdk(monkeypatch):
    _FakeOpenAI.instances.clear()
    _FakeOpenAI.error = None
    monkeypatch.setattr(openai_module, "OpenAI", _FakeOpenAI)


def _driver(**overrides):
    values = {
        "api_key": "SENTINEL_API_KEY", "model": "synthetic-model",
        "base_url": "https://provider.example/openai/v1", "timeout_seconds": 12,
        "max_retries": 1, "max_completion_tokens": 321,
        "organization": "SENTINEL_ORG", "project": "SENTINEL_PROJECT",
        "extra_headers": {"X-Provider-Feature": "SENTINEL_HEADER"},
        "user_agent": "alkimim-tests/1.0", "session_header_name": "x-opencode-session",
    }
    values.update(overrides)
    return ImpleOpenAITextualReportDriver(**values)


def test_official_sdk_request_uses_exact_allowlist_and_opaque_session_header():
    dto = _input()
    _FakeOpenAI.body = json.dumps({
        "clinical_summary": ImpleTemplateTextualReportDriver.buildClinicalSummary(dto)
    }, ensure_ascii=False)
    driver = _driver()
    result = driver.generateReport(dto)
    client = _FakeOpenAI.instances[0]
    assert client.kwargs["api_key"] == "SENTINEL_API_KEY"
    assert client.kwargs["default_headers"]["X-Provider-Feature"] == "SENTINEL_HEADER"
    request = client.request
    assert request["model"] == "synthetic-model"
    assert request["max_completion_tokens"] == 321
    assert set(request["extra_headers"]) == {"x-opencode-session"}
    assert len(request["extra_headers"]["x-opencode-session"]) >= 22
    payload = json.loads(request["messages"][1]["content"])
    assert payload == dto.toProviderDict()
    assert result.content.clinical_summary.startswith("A classificação automatizada favorece Carcinoma papilar (PC)")
    assert result.report_generation.provider_effective == "openai"
    serialized = result.model_dump_json() + json.dumps(driver._safe_snapshot)
    for sentinel in ("SENTINEL_API_KEY", "SENTINEL_ORG", "SENTINEL_PROJECT", "SENTINEL_HEADER"):
        assert sentinel not in serialized


def test_invalid_or_failed_provider_response_uses_deterministic_v3_fallback():
    _FakeOpenAI.body = '{"clinical_summary":"Diagnóstico confirmado."}'
    result = _driver().generateReport(_input())
    assert result.report_generation.fallback is True
    assert result.report_generation.provider_requested == "openai"
    assert result.report_generation.provider_effective == "template"
    assert result.report_generation.fallback_reason == "provider_error"
    assert result.content.clinical_summary == ImpleTemplateTextualReportDriver.buildClinicalSummary(_input())


def test_driver_snapshot_hash_matches_settings_without_secret(monkeypatch):
    for key, value in {
        "TEXTUAL_REPORT_DRIVER": "openai", "TEXTUAL_REPORT_PROMPT_VERSION": "v3",
        "TEXTUAL_REPORT_TIMEOUT_SECONDS": "12", "OPENAI_API_KEY": "SENTINEL_API_KEY",
        "OPENAI_BASE_URL": "https://provider.example/openai/v1", "OPENAI_MODEL": "synthetic-model",
        "OPENAI_ORG_ID": "SENTINEL_ORG", "OPENAI_PROJECT_ID": "SENTINEL_PROJECT",
        "OPENAI_MAX_RETRIES": "1", "OPENAI_MAX_COMPLETION_TOKENS": "321",
        "OPENAI_EXTRA_HEADERS_JSON": '{"X-Provider-Feature":"SENTINEL_HEADER"}',
        "OPENAI_USER_AGENT": "alkimim-tests/1.0", "OPENAI_SESSION_HEADER_NAME": "x-opencode-session",
    }.items():
        monkeypatch.setenv(key, value)
    settings = AppSettings(None)
    driver = _driver()
    assert driver.config_hash == settings.getTextualConfigSnapshot()["config_hash"]


@pytest.mark.parametrize("headers", [
    {"Authorization": "secret"}, {"x-opencode-session": "static"},
    {"User-Agent": "override"}, {"X-Histopathology-Owner": "private"},
])
def test_driver_rejects_header_overrides(headers):
    with pytest.raises(ValueError, match="invalid_textual_configuration"):
        _driver(extra_headers=headers)
