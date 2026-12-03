class TracingController:
    def __init__(self, service):
        self._service = service

    def span(self, name, *, parent=None):
        return self._service.span(name, parent=parent)
