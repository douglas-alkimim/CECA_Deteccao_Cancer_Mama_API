from src.services.ListModelVersionsService import ListModelVersionsService


class ListModelVersionsController:
    def __init__(self, service: ListModelVersionsService) -> None:
        self._service = service

    def execute(self) -> dict:
        return self._service.listVersions()
