import pytest
from pydantic import ValidationError

from src.openapi.HistopathologyReportResponseSchema import HistopathologyReportResponseSchema


def test_legacy_schema_preserves_classification_and_null_optional_results():
    out = HistopathologyReportResponseSchema(laudo_id="legacy", status="finish", classification="cancer").model_dump(mode="json")
    assert out["classification"] == "cancer"
    for name in ("classification_label", "binary_classification", "class_scores", "binary_scores", "heatmap_features", "report_generation"):
        assert out[name] is None


def test_schema_serializes_new_public_result_and_documents_nullability():
    out = HistopathologyReportResponseSchema(
        laudo_id="synthetic", status="finish", classification="arbitrary new class id", classification_label="New label",
        binary_classification="benigno", class_scores={"arbitrary new class id": .7, "other": .3},
        binary_scores={"benigno": .7, "maligno": .3},
        heatmap_features=dict(target_class="arbitrary new class id", status="unavailable"),
        report_generation=dict(llm_version="v2", prompt_version="v2", provider_requested="codex",
            provider_effective="template", fallback=True, fallback_reason="tool_event")).model_dump(mode="json")
    assert out["class_scores"]["arbitrary new class id"] == .7
    assert out["report_generation"]["fallback"] is True
    assert out["report_generation"]["model_effective"] is None
    schema = HistopathologyReportResponseSchema.model_json_schema()
    for name in ("classification_label", "binary_classification", "class_scores", "binary_scores", "heatmap_features", "report_generation"):
        assert {"type": "null"} in schema["properties"][name]["anyOf"]
    assert "enum" not in schema["properties"]["classification"]


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -.01, 1.01])
def test_schema_rejects_invalid_score(score):
    with pytest.raises(ValidationError):
        HistopathologyReportResponseSchema(laudo_id="synthetic", status="finish", class_scores={"class_a": score})


def test_schema_does_not_accept_private_provenance():
    with pytest.raises(ValidationError):
        HistopathologyReportResponseSchema(laudo_id="synthetic", status="finish", report_generation=dict(
            llm_version="v2", prompt_version="v2", provider_requested="template", provider_effective="template", fallback=False,
            endpoint="PRIVATE"))
