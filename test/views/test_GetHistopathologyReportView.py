from unittest.mock import MagicMock

import pytest

from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.HistopathologyReportResponseServiceDTO import HistopathologyReportResponseServiceDTO
from src.views.GetHistopathologyReportView import GetHistopathologyReportView


@pytest.mark.parametrize("status,http_status", [("proc", 202), ("running_inference", 202), ("generating_heatmap", 202), ("generating_report", 202), ("persisting_results", 202), ("finish", 200), ("err_internal", 200), ("err_model", 200), ("err_timeout", 200), ("err_image", 200)])
def test_view_propagates_new_result_fields_and_terminal_status(status, http_status):
    result = HistopathologyReportResponseServiceDTO("report", status, "class_a", .9, "map", "image", "persisted text", None, None, None, None, None,
        classification_label="Label", binary_classification="benigno", class_scores={"class_a": .9, "class_b": .1},
        binary_scores={"benigno": .9, "maligno": .1}, heatmap_features={"status": "unavailable"},
        report_generation=dict(llm_version="v2", prompt_version="v2", provider_requested="template", provider_effective="template", fallback=False))
    controller = MagicMock()
    controller.execute.return_value = result
    code, response = GetHistopathologyReportView(controller).get("report", AuthContextDTO("owner", None, None, ["user"]))
    assert code == http_status
    assert response["classification_label"] == "Label"
    assert response["class_scores"] == result.class_scores
    assert response["binary_scores"] == result.binary_scores
    assert response["binary_classification"] == "benigno"
    assert response["report_generation"]["provider_effective"] == "template"
    assert response["heatmap_features"] == result.heatmap_features
    assert response["report"] == "persisted text"
    controller.execute.assert_called_once_with("report", "owner")
