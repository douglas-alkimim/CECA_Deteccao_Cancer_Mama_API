import inspect

from src.drivers.InterOperationalMetricsDriver import InterOperationalMetricsDriver


def test_operational_metrics_contract_has_only_abstract_observation_and_cleanup():
    assert inspect.isabstract(InterOperationalMetricsDriver)
    assert InterOperationalMetricsDriver.__abstractmethods__ == {"collectMetrics", "close"}
