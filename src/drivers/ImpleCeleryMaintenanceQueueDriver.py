from src.drivers.InterMaintenanceQueueDriver import InterMaintenanceQueueDriver
from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO


class ImpleCeleryMaintenanceQueueDriver(InterMaintenanceQueueDriver):
    def __init__(self, celery_app) -> None:
        self._celery_app = celery_app

    def publishCleanupDemoSessionJob(self, dto: CleanupDemoSessionJobDTO) -> None:
        self._celery_app.send_task(
            "cleanup_demo_session",
            args=[dto.toDict()],
            queue="maintenance",
            delivery_mode=2,
        )

    def scheduleCleanupDemoSessionJob(
        self, dto: CleanupDemoSessionJobDTO, delay_seconds: int
    ) -> None:
        if type(delay_seconds) is not int or delay_seconds < 0:
            raise ValueError("Invalid cleanup retry delay")
        self._celery_app.send_task(
            "cleanup_demo_session",
            args=[dto.toDict()],
            queue="maintenance",
            delivery_mode=2,
            countdown=delay_seconds,
        )
