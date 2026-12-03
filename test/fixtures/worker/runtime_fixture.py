"""Synthetic weights/images and process-local infrastructure doubles."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4, UUID
from datetime import datetime, timezone, timedelta

import cv2
import numpy as np
import torch
from torch import nn

from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO
from src.dto.ImagePathDriverDTO import ImagePathDriverDTO
from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO
from src.drivers.inference_driver.ImplePytorchInferenceDriver import ImplePytorchInferenceDriver


class TinyClassifier(nn.Module):
    def __init__(self, output_count, hidden_dim):
        super().__init__()
        self.backbone = nn.Module()
        self.backbone.features = nn.Sequential(nn.Conv2d(3, 2, 1, bias=False))
        self.classifier = nn.Sequential(nn.Linear(2, hidden_dim), nn.Identity(), nn.Identity(),
            nn.Identity(), nn.Linear(hidden_dim, output_count))

    def forward(self, tensor):
        return self.classifier(self.backbone.features(tensor).mean(dim=(2, 3)))


def writeFixture(directory, *, version="synthetic-worker-v1", bias=3):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    model = TinyClassifier(1, 2)
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
        model.backbone.features[0].weight[0, 0, 0, 0] = 1
        model.classifier[0].weight.copy_(torch.eye(2))
        model.classifier[4].weight[0, 0] = 1
        model.classifier[4].bias.fill_(bias)
    checkpoint = directory / "synthetic.pth"
    torch.save(model.state_dict(), checkpoint)
    config = directory / "classes.json"
    config.write_text(json.dumps({"model_version": version, "weights_path": checkpoint.name,
        "classes": [{"id": "a", "label": "Synthetic A", "binary": "benigno"},
                    {"id": "b", "label": "Synthetic B", "binary": "maligno"}]}), encoding="utf-8")
    rows, columns = np.indices((19, 23))
    image = np.stack(((rows * 13) % 256, (columns * 11) % 256, ((rows + columns) * 9) % 256), axis=2).astype(np.uint8)
    image_path = directory / "synthetic.png"
    assert cv2.imwrite(str(image_path), image)
    return config, checkpoint, image_path


def installDoubles(stack, image_path):
    from src.entrypoints import worker_bootstrap as bootstrap
    health, registry, report, source = Mock(), Mock(), Mock(), Mock()
    health.checkPostgres.return_value = health.checkRedis.return_value = True
    source.resolveImagePath.return_value = ImagePathDriverDTO(str(image_path), True, "available")
    report.updateAttemptStatus.return_value = report.renewReportLease.return_value = True
    report.completeReport.return_value = report.retryReport.return_value = report.failReport.return_value = True
    for name, instance in (("ImpleDependencyHealthDriver", health),
                           ("ImplePostgresModelVersionRegistryDriver", registry),
                           ("ImplePostgresHistopathologyReportDriver", report),
                           ("ImplePostgresImageStorageDriver", source)):
        stack.enter_context(patch.object(bootstrap, name, return_value=instance))
    loads = []

    def load(*args, **kwargs):
        loads.append(str(args[0]))
        return ImplePytorchInferenceDriver(*args, **kwargs, device="cpu", model_factory=TinyClassifier)

    stack.enter_context(patch("src.drivers.inference_driver.ImplePytorchInferenceDriver.ImplePytorchInferenceDriver", side_effect=load))
    return SimpleNamespace(health=health, registry=registry, report=report, source=source, loads=loads)


def addJob(runtime, doubles, *, legacy=False, snapshot=None):
    report_id, attempt = uuid4(), uuid4()
    version = "v0" if legacy else "synthetic-worker-v1"
    if snapshot is None and not legacy:
        snapshot = runtime.inference_registry.getModelSnapshot(version)
        snapshot["textual_config"] = runtime.textual_registry.getTextualSnapshot("v2")
    row = SimpleNamespace(id=report_id, owner_id=str(uuid4()), image_id=1, format="default",
        model_versions={"pre_diagnosis_version": version, "llm_version": "v1" if legacy else "v2"},
        model_snapshot=snapshot, attempt_id=attempt, correlation_id=None)
    now = datetime.now(timezone.utc)
    lease = ReportExecutionLeaseDriverDTO(report_id, attempt, 1, now + timedelta(seconds=600), runtime.worker_id)
    doubles.report.acquireReport.return_value = AcquireReportExecutionResultDriverDTO(
        report_id, "acquired", now, lease=lease)
    doubles.report.findReport.return_value = row
    return {"laudo_id": str(report_id)}
