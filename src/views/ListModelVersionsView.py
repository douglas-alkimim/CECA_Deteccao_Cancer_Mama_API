from src.controllers.ListModelVersionsController import ListModelVersionsController


class ListModelVersionsView:
    def __init__(self, controller: ListModelVersionsController) -> None:
        self._controller = controller

    def get(self) -> tuple[int, dict]:
        return 200, self._controller.execute()
