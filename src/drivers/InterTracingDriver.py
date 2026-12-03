from abc import ABC, abstractmethod
from src.dto.SpanRecordDTO import SpanRecordDTO


class InterTracingDriver(ABC):
    NAMES = frozenset({"http.request", "report.create.controller", "report.create.service",
        "report.create.registry", "report.create.image", "report.create.persist", "report.create.publish",
        "report.create.confirm", "report.create.fail_publication", "worker.job", "worker.acquire",
        "worker.inference", "worker.text", "worker.complete", "worker.process", "worker.heatmap",
        "worker.persist", "worker.retry", "worker.failure"})

    @abstractmethod
    def recordSpan(self, span: SpanRecordDTO) -> None: ...
