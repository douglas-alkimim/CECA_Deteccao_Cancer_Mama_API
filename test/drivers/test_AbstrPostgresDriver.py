import pytest
from src.drivers.AbstrPostgresDriver import AbstrPostgresDriver


def test_postgres_base_cannot_be_instantiated_without_health_query():
    with pytest.raises(TypeError):
        AbstrPostgresDriver("postgresql://synthetic.invalid/test")
