from src.services.DependencyHealthService import DependencyHealthService
from src.services.WorkerReadinessService import WorkerReadinessService


class HealthController:
    def __init__(self, dependencies: DependencyHealthService, workers: WorkerReadinessService) -> None:
        self._dependencies = dependencies
        self._workers = workers

    def check(self) -> dict:
        dependencies = self._dependencies.check()
        dependencies["worker"] = self._workers.check() if dependencies.get("postgres") else False
        return dependencies
