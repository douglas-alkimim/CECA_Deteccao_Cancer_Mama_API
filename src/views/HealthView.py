from fastapi import Response

from src.controllers.HealthController import HealthController


class HealthView:
    def __init__(self, controller: HealthController | None = None) -> None:
        self._controller = controller

    def live(self) -> dict:
        return {"status": "ok", "service": "histopathology-ai-backend"}

    def get(self) -> dict:
        return self.live()

    def ready(self, response: Response) -> dict:
        dependencies = self._controller.check() if self._controller else {"postgres": False, "redis": False, "worker": False}
        ready = all(dependencies.get(name) is True for name in ("postgres", "redis", "worker"))
        response.status_code = 200 if ready else 503
        return {"status": "ok" if ready else "unavailable", "service": "histopathology-ai-backend",
                "dependencies": {name: "ok" if dependencies.get(name) is True else "unavailable"
                                 for name in ("postgres", "redis", "worker")}}
