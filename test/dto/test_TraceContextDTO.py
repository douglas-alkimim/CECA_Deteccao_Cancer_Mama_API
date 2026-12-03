from src.dto.TraceContextDTO import TraceContextDTO


def test_context_contains_only_trace_and_span_ids():
    assert vars(TraceContextDTO("a" * 32, "b" * 16)) == {"trace_id": "a" * 32, "span_id": "b" * 16}
