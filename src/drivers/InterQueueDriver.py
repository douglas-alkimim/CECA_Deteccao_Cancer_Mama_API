from abc import ABC, abstractmethod

from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO


class InterQueueDriver(ABC):
    @abstractmethod
    def publishProcessReportJob(
        self, dto: ProcessHistopathologyReportJobDTO
    ) -> None: ...

    @abstractmethod
    def scheduleProcessReportJob(
        self, dto: ProcessHistopathologyReportJobDTO, delay_seconds: int
    ) -> None:
        """Publish a durable deferred delivery before acknowledging the current one.

        A successful return confirms broker publication, not job execution.
        Any ambiguous/failed publication must raise so the original delivery is
        retained/requeued. Scheduling options are transport metadata; the body
        still contains only laudo_id.
        """
        ...
