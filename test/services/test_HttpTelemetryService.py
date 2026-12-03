from unittest.mock import Mock
from uuid import uuid4

from src.services.HttpTelemetryService import HttpTelemetryService


def test_http_trace_and_metric_dimensions_and_transport_failure():
    driver = Mock()
    service = HttpTelemetryService(driver)
    correlation_id = str(uuid4())
    service.started(correlation_id)
    service.finished(correlation_id, "GET", "/live", 200, 3.5)
    assert [call.args[0].event for call in driver.recordEvent.call_args_list] == ["http.request_started", "http.request_finished"]
    assert all(call.args[0].correlation_id == correlation_id for call in driver.recordEvent.call_args_list)
    metrics = [call.args[0] for call in driver.observeMetric.call_args_list]
    assert {metric.name for metric in metrics} == {"api_requests_total", "api_latency_ms"}
    assert all(metric.labels == {"method": "GET", "endpoint": "/live", "status": "200"} for metric in metrics)
    driver.recordEvent.side_effect = RuntimeError("synthetic-secret")
    service.started(correlation_id)
    service.finished(correlation_id, "GET", "/live", 200, 3.5)


def test_legacy_correlation_is_omitted_while_events_and_metrics_continue():
    driver = Mock()
    service = HttpTelemetryService(driver)
    service.started("synthetic-client-correlation-42")
    service.finished("synthetic-client-correlation-42", "GET", "/live", 200, 1.0)
    assert all(call.args[0].correlation_id is None for call in driver.recordEvent.call_args_list)
    assert driver.observeMetric.call_count == 2
