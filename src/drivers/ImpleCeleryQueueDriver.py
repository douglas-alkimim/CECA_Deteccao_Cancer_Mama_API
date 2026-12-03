from src.drivers.InterQueueDriver import InterQueueDriver
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO


class ImpleCeleryQueueDriver(InterQueueDriver):
    def __init__(self, celery_app) -> None:
        self._celery_app = celery_app

    def publishProcessReportJob(
        self, dto: ProcessHistopathologyReportJobDTO
    ) -> None:
        self._celery_app.send_task(
            "process_histopathology_report",
            args=[dto.toDict()],
            queue="histopathology",
            delivery_mode=2,
        )

    def scheduleProcessReportJob(
        self, dto: ProcessHistopathologyReportJobDTO, delay_seconds: int
    ) -> None:
        if type(delay_seconds) is not int or delay_seconds < 0:
            raise ValueError("Invalid retry delay")
        self._celery_app.send_task(
            "process_histopathology_report",
            args=[dto.toDict()],
            queue="histopathology",
            delivery_mode=2,
            countdown=delay_seconds,
        )
