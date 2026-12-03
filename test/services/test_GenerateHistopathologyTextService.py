import json
from unittest.mock import MagicMock

import pytest

from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.drivers.ImpleLoadedTextualReportRegistryDriver import ImpleLoadedTextualReportRegistryDriver
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.errors.DomainValidationError import DomainValidationError
from src.services.GenerateHistopathologyTextService import GenerateHistopathologyTextService
from test.services.processing_fixtures import predictionResult, reportRow, textualRegistry


def test_llm_receives_only_fresh_allowlist_without_images_context_descriptions_or_ids():
    registry, driver = MagicMock(), MagicMock()
    registry.resolveTextualReportDriver.return_value = driver
    driver.generateReport.side_effect = ImpleTemplateTextualReportDriver().generateReport
    row, prediction = reportRow(), predictionResult()
    result = GenerateHistopathologyTextService(registry).generateText(row, prediction)
    request = driver.generateReport.call_args.args[0]
    exported = request.toProviderDict()
    serialized = json.dumps(exported)
    assert set(exported) == {"classification", "classes", "class_scores", "heatmap_features", "llm_version", "prompt_version"}
    assert "PRIVATE_" not in serialized
    assert str(row.id) not in serialized and row.owner_id not in serialized
    assert "description" not in serialized
    assert "Classe principal: Classe A (a)." in result.report_text
    assert "a=0.8; b=0.2" in result.report_text
    assert result.report_generation.fallback is False


def test_legacy_v1_uses_only_classification_and_score_without_changing_text():
    row, prediction = reportRow(legacy=True, snapshot=False), predictionResult()
    prediction.classification = "cancer"
    result = GenerateHistopathologyTextService(textualRegistry()).generateText(row, prediction)
    assert result.report_text == (
        "Laudo histopatológico automatizado (não substitui avaliação profissional).\n"
        "Classificação: cancer\nConfiança: 0.800\nVersão LLM: v1\n")
    assert result.report_generation.provider_effective == "template"


def test_mismatched_frozen_provenance_is_rejected():
    row = reportRow()
    row.model_snapshot["textual_config"]["config_hash"] = "e" * 64
    registry = MagicMock()
    registry.resolveTextualReportDriver.return_value = ImpleTemplateTextualReportDriver()
    with pytest.raises(DomainValidationError) as failure:
        GenerateHistopathologyTextService(registry).generateText(row, predictionResult())
    assert failure.value.code == "textual_config_snapshot_mismatch"


def test_fallback_keeps_effective_origin_and_requested_snapshot():
    row = reportRow()
    frozen = row.model_snapshot["textual_config"]
    frozen.update(provider_requested="ollama", model_requested="synthetic-model", config_hash="f" * 64)
    registry, driver = MagicMock(), MagicMock()
    registry.resolveTextualReportDriver.return_value = driver
    template = ImpleTemplateTextualReportDriver()
    driver.generateReport.side_effect = lambda request: template.generateFallback(
        request, provider_requested="ollama", model_requested="synthetic-model", prompt_hash=frozen["prompt_hash"],
        config_hash=frozen["config_hash"], reason="provider_timeout")
    result = GenerateHistopathologyTextService(registry).generateText(row, predictionResult())
    assert result.report_generation.fallback is True
    assert result.report_generation.provider_effective == "template"
    assert result.report_generation.provider_requested == "ollama"
    assert "Classe principal: Classe A" in result.report_text


def test_missing_required_scores_does_not_invent_v2_data():
    registry = MagicMock()
    prediction = predictionResult()
    prediction.class_scores = None
    with pytest.raises(DomainValidationError):
        GenerateHistopathologyTextService(registry).generateText(reportRow(), prediction)
    registry.resolveTextualReportDriver.return_value.generateReport.assert_not_called()


def test_v3_composes_exactly_two_paragraphs_with_authoritative_note_and_full_label():
    template = ImpleTemplateTextualReportDriver(prompt_version="v3")
    registry = ImpleLoadedTextualReportRegistryDriver({"v3": template})
    component_base = {
        "architecture": "resnext50_32x4d", "checkpoint_sha256": "a" * 64,
        "output_type": "class_logits", "positive_class_id": None,
        "unknown_class_id": "desconhecido", "preprocessing": {}, "gradcam_target_layer": "backbone.layer4",
    }
    components = [
        {**component_base, "role": "binary", "output_type": "one_logit", "positive_class_id": "maligno",
         "unknown_class_id": None, "classes": [{"id": "benigno", "label": "Benigno"},
                                                {"id": "maligno", "label": "Maligno"}]},
        {**component_base, "role": "benign_branch", "classes": [
            {"id": "F", "label": "Fibroadenoma"}, {"id": "TA", "label": "Adenoma tubular"},
            {"id": "desconhecido", "label": "Subtipo não coberto pelo ramo benigno"}]},
        {**component_base, "role": "malignant_branch", "architecture": "densenet121",
         "gradcam_target_layer": "features.denseblock4", "classes": [
             {"id": "DC", "label": "Carcinoma ductal"}, {"id": "MC", "label": "Carcinoma mucinoso"},
             {"id": "PC", "label": "Carcinoma papilar"},
             {"id": "desconhecido", "label": "Subtipo não coberto pelo ramo maligno"}]},
    ]
    row = reportRow()
    row.model_versions = {"pre_diagnosis_version": "breakhis-three-model-v3", "llm_version": "v3"}
    row.model_snapshot = {"schema_version": 2, "components": components,
                          "textual_config": registry.getTextualSnapshot("v3")}
    feature_base = {
        "feature_schema_version": "v3", "model_version": "breakhis-three-model-v3",
        "bundle_id": "breakhis-three-model-v3-20261202", "checkpoint_sha256": "a" * 64,
        "status": "available", "high_activation_fraction": 0.2,
        "quadrant_activation_share": {"upper_left": 0.25, "upper_right": 0.25,
                                      "lower_left": 0.25, "lower_right": 0.25},
        "dominant_region_share": 0.4,
    }
    branch_scores = {"DC": 0.1, "MC": 0.1, "PC": 0.7, "desconhecido": 0.1}
    prediction = PredictionResultDriverDTO(
        classification="PC", classification_label="Carcinoma papilar", confidence=0.7,
        binary_classification="maligno", class_scores=dict(branch_scores), branch_scores=branch_scores,
        binary_scores={"benigno": 0.1, "maligno": 0.9}, route="maligno", final_class="PC",
        heatmap_features={**feature_base, "stage": "branch", "component_role": "malignant_branch",
                          "target_class": "PC", "dominant_region": "center"},
        binary_heatmap_features={**feature_base, "stage": "binary", "component_role": "binary",
                                 "target_class": "maligno", "dominant_region": "upper_right"},
        heatmap_base64="synthetic", binary_heatmap_base64="synthetic", input_image_base64="synthetic",
        bundle_id="breakhis-three-model-v3-20261202", metadata={},
    )
    result = GenerateHistopathologyTextService(registry).generateText(row, prediction)
    paragraphs = result.report_text.split("\n\n")
    assert len(paragraphs) == 2
    assert "Carcinoma papilar (PC)" in paragraphs[0]
    assert "maior relevância relativa na região superior direita" in paragraphs[0]
    assert "maior relevância relativa na região central" in paragraphs[0]
    assert paragraphs[1].startswith("Nota de revisão — remover antes de finalizar:")
    assert "Score técnico de confiança 0.7" in paragraphs[1]
