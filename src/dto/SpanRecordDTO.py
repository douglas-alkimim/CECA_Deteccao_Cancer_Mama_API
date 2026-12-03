from dataclasses import dataclass


@dataclass(frozen=True)
class SpanRecordDTO:
    name: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    phase: str
    timestamp: str
    duration_ms: float | None = None
    status: str | None = None
