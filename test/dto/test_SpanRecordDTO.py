from src.dto.SpanRecordDTO import SpanRecordDTO


def test_span_record_contains_no_payload():
    assert "payload" not in vars(SpanRecordDTO("http.request", "a" * 32, "b" * 16, None, "start", "now"))
