"""Compute transparent per-image validation metrics from frozen release outputs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


def _load_branch(path: Path) -> tuple[dict, dict[str, dict]]:
    document = json.loads(path.read_text(encoding="utf-8"))
    metadata, rows = document["metadata"], document["rows"]
    if (metadata.get("split") != "val" or metadata.get("test_accessed") is not False
            or metadata.get("row_count") != 963 or len(rows) != 963):
        raise ValueError(f"invalid frozen validation output: {path}")
    indexed = {row["image_path"]: row for row in rows}
    if len(indexed) != 963 or any(row.get("split") != "val" for row in rows):
        raise ValueError(f"duplicate or non-validation row: {path}")
    return metadata, indexed


def _prediction(row: dict) -> str:
    probabilities = row["probabilities"]
    if (len(probabilities) != len(row["class_ids"]) or any(type(value) not in {int, float}
                                                            or not 0 <= value <= 1 for value in probabilities)
            or abs(sum(probabilities) - 1) > 1e-5):
        raise ValueError("invalid probability vector")
    return row["class_ids"][max(range(len(probabilities)), key=probabilities.__getitem__)]


def _confusion(labels: list[str], truth: list[str], predicted: list[str]) -> dict:
    return {actual: {guess: sum(1 for left, right in zip(truth, predicted)
                                if left == actual and right == guess) for guess in labels}
            for actual in labels}


def _metrics(labels: list[str], truth: list[str], predicted: list[str]) -> dict:
    recalls, f1s, supports = {}, {}, Counter(truth)
    for label in labels:
        tp = sum(left == right == label for left, right in zip(truth, predicted))
        fp = sum(left != label and right == label for left, right in zip(truth, predicted))
        fn = sum(left == label and right != label for left, right in zip(truth, predicted))
        recalls[label] = tp / (tp + fn) if tp + fn else None
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = recalls[label] or 0.0
        f1s[label] = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "images": len(truth), "accuracy": sum(a == b for a, b in zip(truth, predicted)) / len(truth),
        "macro_f1": sum(f1s.values()) / len(labels), "recall_by_class": recalls,
        "support_by_class": {label: supports[label] for label in labels},
        "confusion": _confusion(labels, truth, predicted),
    }


def evaluate(release: Path, output: Path) -> dict:
    binary_path = release / "models" / "binary" / "predictions_val.csv"
    with binary_path.open(encoding="utf-8", newline="") as stream:
        binary_rows = list(csv.DictReader(stream))
    if len(binary_rows) != 963 or any(row["split"] != "val" for row in binary_rows):
        raise ValueError("binary output is not the frozen 963-image validation set")
    binary = {row["image_path"]: row for row in binary_rows}
    benign_meta, benign = _load_branch(release / "results" / "validation" / "benign_resnext_predictions_val.json")
    malignant_meta, malignant = _load_branch(release / "results" / "validation" / "malignant_densenet_predictions_val.json")
    paths = set(binary)
    if len(paths) != 963 or paths != set(benign) or paths != set(malignant):
        raise ValueError("validation image identities differ across components")

    records = []
    bases = defaultdict(lambda: {"images": 0, "route_errors": 0, "flow_correct": 0})
    for path in sorted(paths):
        binary_row, benign_row, malignant_row = binary[path], benign[path], malignant[path]
        true_binary = binary_row["binary_label"]
        route = binary_row["predicted_binary"]
        benign_pred, malignant_pred = _prediction(benign_row), _prediction(malignant_row)
        branch_pred = benign_pred if route == "benigno" else malignant_pred
        true_branch = benign_row["label"] if true_binary == "benigno" else malignant_row["label"]
        final_truth, final_pred = f"{true_binary}/{true_branch}", f"{route}/{branch_pred}"
        record = {
            "image_path": path, "image_sha256": benign_row["image_sha256"],
            "numeric_base": binary_row["numeric_base"], "magnification": binary_row["magnification"],
            "true_binary": true_binary, "predicted_route": route,
            "benign_truth": benign_row["label"], "benign_predicted": benign_pred,
            "malignant_truth": malignant_row["label"], "malignant_predicted": malignant_pred,
            "flow_truth": final_truth, "flow_predicted": final_pred,
            "route_error": route != true_binary, "flow_correct": final_truth == final_pred,
        }
        records.append(record)
        base = bases[record["numeric_base"]]
        base["images"] += 1
        base["route_errors"] += int(record["route_error"])
        base["flow_correct"] += int(record["flow_correct"])

    true_binary = [row["true_binary"] for row in records]
    routes = [row["predicted_route"] for row in records]
    benign_support = [row for row in records if row["true_binary"] == "benigno"]
    malignant_support = [row for row in records if row["true_binary"] == "maligno"]
    flow_labels = [f"benigno/{item}" for item in ("F", "TA", "desconhecido")]
    flow_labels += [f"maligno/{item}" for item in ("DC", "MC", "PC", "desconhecido")]
    result = {
        "schema_version": 1, "split": "val", "test_accessed": False,
        "image_count": 963, "full_id_count": 12, "numeric_base_count": len(bases),
        "sources": {
            "binary_sha256": hashlib.sha256(binary_path.read_bytes()).hexdigest(),
            "benign_checkpoint_sha256": benign_meta["checkpoint_sha256"],
            "malignant_checkpoint_sha256": malignant_meta["checkpoint_sha256"],
        },
        "binary": _metrics(["benigno", "maligno"], true_binary, routes),
        "binary_sensitivity_malignant": sum(a == b == "maligno" for a, b in zip(true_binary, routes)) / true_binary.count("maligno"),
        "binary_specificity_benign": sum(a == b == "benigno" for a, b in zip(true_binary, routes)) / true_binary.count("benigno"),
        "benign_branch_isolated": _metrics(
            ["F", "TA", "desconhecido"], [row["benign_truth"] for row in benign_support],
            [row["benign_predicted"] for row in benign_support]),
        "malignant_branch_isolated": _metrics(
            ["DC", "MC", "PC", "desconhecido"], [row["malignant_truth"] for row in malignant_support],
            [row["malignant_predicted"] for row in malignant_support]),
        "routed_flow": _metrics(flow_labels, [row["flow_truth"] for row in records],
                                [row["flow_predicted"] for row in records]),
        "route_errors": sum(row["route_error"] for row in records),
        "unknown_predictions": {
            "benign_isolated_on_support": sum(row["benign_predicted"] == "desconhecido" for row in benign_support),
            "malignant_isolated_on_support": sum(row["malignant_predicted"] == "desconhecido" for row in malignant_support),
            "routed": sum(row["flow_predicted"].endswith("/desconhecido") for row in records),
        },
        "denominators_by_numeric_base": dict(sorted(bases.items())),
        "offline_per_id_context": {
            "binary": "10/12", "benign_isolated": "7/12", "malignant_isolated": "8/12",
            "routed_flow": "6/12", "malignant_MC": "0/2",
            "note": "Contexto offline por ID; não é métrica por imagem da API.",
        },
        "limitations": [
            "Validação exploratória; nenhum checkpoint foi recomendado para uso clínico.",
            "Scores não são probabilidades clínicas calibradas.",
            "O conjunto de teste de 1.330 imagens permaneceu lacrado e não foi lido.",
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "metrics-per-image.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (output / "predictions-per-image.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", type=Path, default=Path("artifacts/models/breakhis-three-model-v3-20261129"))
    parser.add_argument("--output", type=Path, default=Path(".runtime/validation/composite"))
    args = parser.parse_args()
    result = evaluate(args.release, args.output)
    print(json.dumps({"images": result["image_count"], "route_errors": result["route_errors"],
                      "flow_accuracy": result["routed_flow"]["accuracy"],
                      "flow_macro_f1": result["routed_flow"]["macro_f1"],
                      "test_accessed": result["test_accessed"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
