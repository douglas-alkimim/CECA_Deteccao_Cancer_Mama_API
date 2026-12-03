from dataclasses import dataclass


@dataclass(frozen=True)
class TraceContextDTO:
    trace_id: str
    span_id: str
