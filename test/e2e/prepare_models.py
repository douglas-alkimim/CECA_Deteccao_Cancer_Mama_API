"""Create random untrained multilogit checkpoints locally, without downloads."""
import hashlib
import json
from pathlib import Path

import torch

from src.drivers.inference_driver.ImplePytorchInferenceDriver import _ResNextClassifier


def prepareModels():
    torch.set_num_threads(1)
    torch.manual_seed(8104)
    root = Path("/tmp/e2e-models")
    root.mkdir(exist_ok=True)
    model = _ResNextClassifier(3, 2048)
    with torch.no_grad():
        model.classifier[1].weight.zero_()
        model.classifier[1].weight[0].fill_(0.0001)
        model.classifier[1].bias.copy_(torch.tensor([0.4, 0.35, 0.25]).log())
    for version, available in (("synthetic-multi-v1", True), ("synthetic-flat-v1", False)):
        if not available:
            with torch.no_grad():
                model.classifier[1].weight.zero_()
        weights = root / f"{version}.pth"
        torch.save(model.state_dict(), weights)
        config = {"schema_version": 1, "model_version": version, "weights_path": str(weights),
                  "architecture": "resnext50_32x4d", "output_type": "class_logits",
                  "classes": [{"id": "a", "label": "Classe A sintética", "binary": "benigno"},
                              {"id": "b", "label": "Classe B sintética", "binary": "maligno"},
                              {"id": "c", "label": "Classe C sintética", "binary": "maligno"}]}
        path = root / f"{version}.json"
        path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file()}
    (root / "manifest.json").write_text(json.dumps(manifest))


if __name__ == "__main__":
    prepareModels()
