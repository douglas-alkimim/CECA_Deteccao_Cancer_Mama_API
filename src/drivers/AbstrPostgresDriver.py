import json
from abc import ABC, abstractmethod

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


class AbstrPostgresDriver(ABC):
    def __init__(self, database_url: str) -> None:
        self._engine: Engine = create_engine(database_url, pool_pre_ping=True)

    def _serializeJson(self, value: dict | None) -> str:
        return json.dumps(value or {})

    @abstractmethod
    def _healthQuery(self) -> None: ...
