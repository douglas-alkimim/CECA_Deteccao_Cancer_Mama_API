from src.models.HistopathologyReportModel import HistopathologyReportModel


def test_histopathology_report_model_defaults():
    model = HistopathologyReportModel(owner_id="u1", image_id=123)
    assert model.status == "proc"
    assert model.owner_id == "u1"
    assert model.image_id == 123
    assert model.model_versions == {}
    assert model.web_session_id is None
