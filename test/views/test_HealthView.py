from src.views.HealthView import HealthView
from fastapi import Response
from unittest.mock import Mock
import pytest


def test_health_view_returns_ok():
    view = HealthView()
    assert view.get()["status"] == "ok"


def test_live_never_checks_dependencies():
    controller = Mock()
    assert HealthView(controller).live()["status"] == "ok"
    controller.check.assert_not_called()


@pytest.mark.parametrize("dependency", [None, "postgres", "redis", "worker"])
def test_ready_reports_real_dependencies_safely(dependency):
    controller = Mock()
    controller.check.return_value = {name: name != dependency for name in ("postgres", "redis", "worker")}
    response = Response()
    result = HealthView(controller).ready(response)
    assert response.status_code == (200 if dependency is None else 503)
    assert result["status"] == ("ok" if dependency is None else "unavailable")
    assert set(result["dependencies"]) == {"postgres", "redis", "worker"}
