from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import re
import time
from uuid import uuid4

from src.drivers.InterTracingDriver import InterTracingDriver
from src.dto.SpanRecordDTO import SpanRecordDTO
from src.dto.TraceContextDTO import TraceContextDTO


class TracingService:
    def __init__(self, driver):
        self._driver = driver
        self._current = ContextVar("trace_context", default=None)

    def _record(self, record):
        try:
            self._driver.recordSpan(record)
        except Exception:
            pass

    @staticmethod
    def _validParent(parent):
        return (type(parent) is TraceContextDTO and isinstance(parent.trace_id, str)
                and isinstance(parent.span_id, str)
                and re.fullmatch(r"[0-9a-f]{32}", parent.trace_id) is not None
                and re.fullmatch(r"[0-9a-f]{16}", parent.span_id) is not None)

    @contextmanager
    def detachedSpan(self, name, *, parent=None):
        """Measure work that starts on another thread without transferring ContextVar tokens."""
        if name not in InterTracingDriver.NAMES:
            raise ValueError("invalid_span_name")
        parent = parent if self._validParent(parent) else None
        ctx = TraceContextDTO(parent.trace_id if parent else uuid4().hex, uuid4().hex[:16])
        parent_id = parent.span_id if parent else None
        start = time.perf_counter()
        self._record(SpanRecordDTO(name, ctx.trace_id, ctx.span_id, parent_id, "start", datetime.now(timezone.utc).isoformat()))
        status = "ok"
        try:
            yield ctx
        except BaseException:
            status = "error"
            raise
        finally:
            self._record(SpanRecordDTO(name, ctx.trace_id, ctx.span_id, parent_id, "end", datetime.now(timezone.utc).isoformat(),
                                       (time.perf_counter() - start) * 1000, status))

    @contextmanager
    def span(self, name, *, parent=None):
        if name not in InterTracingDriver.NAMES:
            raise ValueError("invalid_span_name")
        parent = parent if parent is not None else self._current.get()
        if parent is not None and not self._validParent(parent):
            parent = None
        ctx = TraceContextDTO(parent.trace_id if parent else uuid4().hex, uuid4().hex[:16])
        parent_id = parent.span_id if parent else None
        now = lambda: datetime.now(timezone.utc).isoformat()
        start = time.perf_counter()
        token = self._current.set(ctx)
        self._record(SpanRecordDTO(name, ctx.trace_id, ctx.span_id, parent_id, "start", now()))
        status = "ok"
        try:
            yield ctx
        except BaseException:
            status = "error"
            raise
        finally:
            self._record(SpanRecordDTO(name, ctx.trace_id, ctx.span_id, parent_id, "end", now(),
                                       (time.perf_counter() - start) * 1000, status))
            self._current.reset(token)
