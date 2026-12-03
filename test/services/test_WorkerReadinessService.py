from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO
from src.services.WorkerReadinessService import WorkerReadinessService


def bindings():
    return [ModelVersionRegistrationDriverDTO(version, kind, "synthetic", True, {"snapshot": True}, "a" * 64, "same-worker", datetime.now(timezone.utc))
            for version, kind in [("model", "classification"), ("v2", "llm")]]


def test_readiness_requests_one_coherent_combination_without_running_models():
    registry = Mock()
    registry.findCompatibleWorker.return_value = bindings()
    assert WorkerReadinessService(registry, [("model", "v2")]).check()
    args = registry.findCompatibleWorker.call_args.args[0]
    assert [(item.version, item.type) for item in args] == [("model", "classification"), ("v2", "llm")]
    registry.findModelVersion.assert_not_called()


@pytest.mark.parametrize("change", [{"worker_id": "other-worker"}, {"heartbeat_at": None}, {"is_active": False},
                                    {"config_hash": None}, {"model_snapshot": None}, {"version": "wrong"}])
def test_partial_or_split_bindings_never_become_ready(change):
    registry = Mock()
    result = bindings()
    result[1] = replace(result[1], **change)
    registry.findCompatibleWorker.return_value = result
    assert not WorkerReadinessService(registry, [("model", "v2")]).check()


@pytest.mark.parametrize("result", [None, [], bindings()[:1]])
def test_unavailable_combination_is_not_ready(result):
    registry = Mock()
    registry.findCompatibleWorker.return_value = result
    assert not WorkerReadinessService(registry, [("model", "v2")]).check()


def test_registry_error_and_empty_selection_are_not_ready():
    registry = Mock()
    registry.findCompatibleWorker.side_effect = RuntimeError("synthetic-secret")
    assert not WorkerReadinessService(registry, [("model", "v2")]).check()
    assert not WorkerReadinessService(registry, []).check()
