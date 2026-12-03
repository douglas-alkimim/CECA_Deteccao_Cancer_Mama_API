import json

import pytest
from pydantic import ValidationError

from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO


def test_provider_allowlist_and_optional_descriptions(textual_payload):
    dto = GenerateTextualReportDriverDTO(**textual_payload)
    out = dto.toProviderDict()
    assert set(out) == {"classification", "classes", "class_scores", "heatmap_features", "llm_version", "prompt_version"}
    assert "description" not in out["classes"][0]
    assert out["classes"][1]["description"] == "Referência sintética."
    assert out["heatmap_features"]["high_activation_fraction"] is None
    assert set(out["heatmap_features"]["quadrant_activation_share"].values()) == {None}
    assert json.loads(json.dumps(out, allow_nan=False)) == out


@pytest.mark.parametrize("field", [
    "patient_context", "metadata", "image_path", "input_image_base64", "heatmap_base64", "pixels", "matrix",
    "image_url", "laudo_id", "image_id", "owner_id", "identity_hash", "correlation_id", "request_id",
])
def test_v2_rejects_prohibited_fields(textual_payload, field):
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload, **{field: "SENTINEL"})


@pytest.mark.parametrize("target", ["classification", "classes", "heatmap_features"])
def test_rejects_prohibited_nested_fields(textual_payload, target):
    nested = textual_payload[target]
    if isinstance(nested, list):
        nested = nested[0]
    nested["image_base64"] = "SENTINEL"
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


def test_v1_bridge_discards_old_arguments_and_preserves_template():
    dto = GenerateTextualReportDriverDTO("cancer", 0.982, {"secret": "SENTINEL"}, {"patient": "SENTINEL"}, "v1")
    assert not hasattr(dto, "metadata")
    assert not hasattr(dto, "patient_context")
    assert "SENTINEL" not in repr(dto.__dict__) + dto.model_dump_json() + json.dumps(dto.toDict())
    assert dto.classification.label is None and dto.classification.binary is None
    text = ImpleTemplateTextualReportDriver().generateReport(dto).report_text
    assert "Classificação: cancer" in text and "0.982" in text and "SENTINEL" not in text
    with pytest.raises(ValueError, match="local-template"):
        dto.toProviderDict()


def test_legacy_bridge_does_not_swallow_unknown_arguments():
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(classification="cancer", confidence=0.982, llm_version="v1", image_path="SENTINEL")


def test_provider_revalidates_mutated_nested_collections(textual_payload):
    dto = GenerateTextualReportDriverDTO(**textual_payload)
    dto.class_scores["a"] = float("nan")
    with pytest.raises(ValidationError):
        dto.toProviderDict()


def test_mutated_invalid_score_does_not_leak_in_serializer_warning(textual_payload, recwarn, capsys):
    dto = GenerateTextualReportDriverDTO(**textual_payload)
    sentinel = "SERIALIZER_PRIVATE_SYNTHETIC"
    dto.class_scores["a"] = sentinel
    with pytest.raises(ValueError, match="invalid_textual_input") as error:
        dto.toProviderDict()
    assert sentinel not in str(error.value)
    assert not recwarn.list
    captured = capsys.readouterr()
    assert sentinel not in captured.out + captured.err


def test_new_profile_cannot_fabricate_legacy_attributes(textual_payload):
    textual_payload["classification"] = {"id": "cancer", "confidence": 0.982}
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


@pytest.mark.parametrize("field", ["classes", "heatmap_features", "class_scores", "prompt_version"])
@pytest.mark.parametrize("missing", [True, False])
def test_v2_requires_complete_transport_even_for_unavailable_heatmap(textual_payload, field, missing):
    if missing:
        del textual_payload[field]
    else:
        textual_payload[field] = None
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


def test_rejects_reported_regression_without_classes_features_or_consistent_scores():
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(
            classification={"id": "a", "label": "A", "binary": "benigno", "confidence": 0.9},
            llm_version="v2", class_scores={"a": 0.1}, prompt_version="v2",
        ).toProviderDict()


@pytest.mark.parametrize("scores", [{"a": 0.6, "b": 0.1}, {"a": 0.6, "b": 0.9}, {"a": 0.6}, {"a": 0.6, "c": 0.4}])
def test_rejects_incomplete_mismatched_or_unnormalized_scores(textual_payload, scores):
    textual_payload["class_scores"] = scores
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


@pytest.mark.parametrize("field,value", [("confidence", 0.9), ("label", "Outra classe"), ("binary", "maligno")])
def test_rejects_winning_fields_inconsistent_with_authoritative_classes(textual_payload, field, value):
    textual_payload["classification"][field] = value
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


def test_rejects_duplicate_configured_ids(textual_payload):
    textual_payload["classes"].append(dict(textual_payload["classes"][0]))
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


def test_rejects_heatmap_target_that_differs_from_winning_class(textual_payload):
    textual_payload["heatmap_features"]["target_class"] = "b"
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


def test_preserves_class_order_and_accepts_tied_winner_without_selecting_one(textual_payload):
    textual_payload["classification"] = {"id": "b", "label": "Classe B", "binary": "maligno", "confidence": 0.5}
    textual_payload["class_scores"] = {"a": 0.5, "b": 0.5}
    textual_payload["heatmap_features"]["target_class"] = "b"
    out = GenerateTextualReportDriverDTO(**textual_payload).toProviderDict()
    assert out["classification"]["id"] == "b"
    assert [item["id"] for item in out["classes"]] == ["a", "b"]


def test_rejects_winning_class_below_another_score(textual_payload):
    textual_payload["classification"]["confidence"] = 0.4
    textual_payload["class_scores"] = {"a": 0.4, "b": 0.6}
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**textual_payload)


def test_rejects_strictly_higher_alternative_even_with_tiny_difference(textual_payload):
    textual_payload["classification"]["confidence"] = 0.4999999
    textual_payload["class_scores"] = {"a": 0.4999999, "b": 0.5000001}
    with pytest.raises(ValidationError, match="lower than another class score"):
        GenerateTextualReportDriverDTO(**textual_payload)


def test_accepts_only_small_transport_rounding_difference(textual_payload):
    textual_payload["class_scores"]["a"] += 1e-7
    out = GenerateTextualReportDriverDTO(**textual_payload).toProviderDict()
    assert out["class_scores"]["a"] == textual_payload["class_scores"]["a"]
    assert out["classification"]["confidence"] == 0.6


@pytest.mark.parametrize("mutation", ["scores", "duplicate", "missing_class", "label", "binary", "target", "missing_features", "missing_classes"])
def test_provider_revalidates_all_integrity_constraints_after_mutation(textual_payload, mutation):
    dto = GenerateTextualReportDriverDTO(**textual_payload)
    if mutation == "scores":
        dto.class_scores.update({"a": 0.9, "b": 0.1})
    elif mutation == "duplicate":
        dto.classes.append(dto.classes[0])
    elif mutation == "missing_class":
        dto.classes.pop()
    elif mutation == "label":
        dto.classes[0] = dto.classes[0].model_copy(update={"label": "Outra classe"})
    elif mutation == "binary":
        dto.classes[0] = dto.classes[0].model_copy(update={"binary": "maligno"})
    elif mutation == "target":
        dto = dto.model_copy(update={"heatmap_features": dto.heatmap_features.model_copy(update={"target_class": "b"})})
    elif mutation == "missing_features":
        dto = dto.model_copy(update={"heatmap_features": None})
    elif mutation == "missing_classes":
        dto = dto.model_copy(update={"classes": None})
    with pytest.raises(ValidationError):
        dto.toProviderDict()


def _v3Payload():
    provenance = {
        "feature_schema_version": "v3", "model_version": "breakhis-three-model-v3",
        "bundle_id": "breakhis-three-model-v3-20261202", "checkpoint_sha256": "a" * 64,
        "method": "grad_cam", "normalization": "min_max_per_image", "status": "available",
        "high_activation_threshold": 0.7, "high_activation_fraction": 0.2,
        "quadrant_activation_share": {"upper_left": 0.25, "upper_right": 0.25,
                                      "lower_left": 0.25, "lower_right": 0.25},
        "dominant_region": "upper_right", "dominant_region_share": 0.4, "synthetic": False,
    }
    return {
        "classification": {"id": "PC", "label": "Carcinoma papilar",
                           "binary": "maligno", "confidence": 0.7},
        "classes": [
            {"id": "DC", "label": "Carcinoma ductal", "binary": "maligno"},
            {"id": "MC", "label": "Carcinoma mucinoso", "binary": "maligno"},
            {"id": "PC", "label": "Carcinoma papilar", "binary": "maligno"},
            {"id": "desconhecido", "label": "Subtipo não coberto pelo ramo maligno", "binary": "maligno"},
        ],
        "class_scores": {"DC": 0.1, "MC": 0.1, "PC": 0.7, "desconhecido": 0.1},
        "heatmap_features": {**provenance, "stage": "branch", "component_role": "malignant_branch",
                             "target_class": "PC", "dominant_region": "center"},
        "route": "maligno", "binary_scores": {"benigno": 0.1, "maligno": 0.9},
        "binary_heatmap_features": {**provenance, "stage": "binary", "component_role": "binary",
                                    "target_class": "maligno"},
        "llm_version": "v3", "prompt_version": "v3",
    }


def test_v3_provider_projection_is_exact_and_strips_technical_provenance():
    output = GenerateTextualReportDriverDTO(**_v3Payload()).toProviderDict()
    assert set(output) == {"classification", "classes", "branch_scores", "route", "binary_scores",
                           "llm_version", "prompt_version", "heatmaps"}
    assert set(output["heatmaps"]) == {"binary", "branch"}
    assert set(output["heatmaps"]["binary"]) == {
        "dominant_region", "dominant_region_share", "high_activation_fraction"
    }
    serialized = json.dumps(output)
    for forbidden in ("bundle_id", "checkpoint", "quadrant", "model_version", "matrix", "image"):
        assert forbidden not in serialized


def test_v3_unavailable_map_is_null_and_requires_complete_composite_input():
    payload = _v3Payload()
    unavailable = dict(payload["heatmap_features"])
    unavailable.update(status="unavailable", high_activation_fraction=None,
                       quadrant_activation_share={"upper_left": None, "upper_right": None,
                                                  "lower_left": None, "lower_right": None},
                       dominant_region=None, dominant_region_share=None)
    payload["heatmap_features"] = unavailable
    assert GenerateTextualReportDriverDTO(**payload).toProviderDict()["heatmaps"]["branch"] is None
    payload.pop("binary_scores")
    with pytest.raises(ValidationError):
        GenerateTextualReportDriverDTO(**payload)
