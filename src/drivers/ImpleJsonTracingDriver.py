import json
import math
import re
import sys
import threading
from dataclasses import asdict
from datetime import datetime

from src.drivers.InterTracingDriver import InterTracingDriver
from src.dto.SpanRecordDTO import SpanRecordDTO


class ImpleJsonTracingDriver(InterTracingDriver):
    def __init__(self, stream=None):
        self._stream = stream if stream is not None else sys.stdout
        self._lock = threading.Lock()

    def recordSpan(self, span: SpanRecordDTO) -> None:
        try:
            timestamp = getattr(span, "timestamp", None)
            timestamp_valid = isinstance(timestamp, str) and datetime.fromisoformat(timestamp).tzinfo is not None
        except (ValueError, TypeError, AttributeError):
            timestamp_valid = False
        if (type(span) is not SpanRecordDTO or span.name not in self.NAMES
            or not timestamp_valid
            or not re.fullmatch(r"[0-9a-f]{32}", span.trace_id)
            or not re.fullmatch(r"[0-9a-f]{16}", span.span_id)
            or (span.parent_span_id is not None and not re.fullmatch(r"[0-9a-f]{16}", span.parent_span_id))
            or span.phase not in {"start", "end"}
            or (span.phase == "start" and (span.duration_ms is not None or span.status is not None))
            or (span.phase == "end" and (span.status not in {"ok", "error"} or type(span.duration_ms) not in {float, int} or not math.isfinite(span.duration_ms) or span.duration_ms < 0))):
            raise ValueError("invalid_span")
        record = {"kind": "span", **asdict(span)}
        with self._lock:
            self._stream.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
            self._stream.flush()
