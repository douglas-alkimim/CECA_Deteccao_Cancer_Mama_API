import pytest
from pydantic import ValidationError
from src.openapi.HistopathologyReportStatusResponseSchema import HistopathologyReportStatusResponseSchema


def test_unmeasured_progress_is_null_and_percentages_are_bounded():
    assert HistopathologyReportStatusResponseSchema(laudo_id="id", status="proc").progress is None
    with pytest.raises(ValidationError):
        HistopathologyReportStatusResponseSchema(laudo_id="id", status="proc", progress=101)
    assert HistopathologyReportStatusResponseSchema.model_json_schema()["examples"][0]["progress"] is None
