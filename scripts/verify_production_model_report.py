"""Reconcile the canonical production-model report with retained structured data."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "artifacts" / "models" / "breakhis-three-model-v3-20261129"
REPORT = ROOT / "docs" / "modelos-em-producao.md"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(report_path: Path = REPORT, release: Path = RELEASE) -> dict:
    report = report_path.read_text(encoding="utf-8")
    comparison_path = release / "metrics" / "comparison_val.json"
    comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
    manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    dense = comparison["candidates"]["malignant_densenet"]
    facts = {
        "images": comparison["inventory"]["image_count"],
        "ids": comparison["inventory"]["full_id_count"],
        "bases": comparison["inventory"]["numeric_base_count"],
        "binary_correct": comparison["binary"]["per_id"]["correct"],
        "binary_macro_f1": comparison["binary"]["per_id"]["macro_f1"],
        "benign_correct": comparison["benign_branch"]["per_id"]["correct"],
        "benign_macro_f1": comparison["benign_branch"]["per_id"]["macro_f1"],
        "malignant_correct": dense["malignant_branch"]["per_id"]["correct"],
        "malignant_macro_f1": dense["malignant_branch"]["per_id"]["macro_f1"],
        "routed_correct": dense["global_routed"]["per_id"]["correct"],
        "routed_macro_f1": dense["global_routed"]["per_id"]["macro_f1"],
        "per_image_accuracy": dense["global_routed"]["per_image"]["accuracy"],
        "per_image_macro_f1": dense["global_routed"]["per_image"]["macro_f1"],
        "route_errors": sum(
            row["predicted_binary"] != row["binary_label"] for row in comparison["per_image"]
        ),
    }
    required_fragments = {
        "inventory": "| Validação | 963 | 10 | 12 |",
        "binary": "10/12",
        "benign": "7/12",
        "malignant": "8/12",
        "routed": "6/12",
        "binary_f1": "0,778",
        "benign_f1": "0,522",
        "malignant_f1": "0,514",
        "routed_f1": "0,405",
        "image_accuracy": str(facts["per_image_accuracy"]).replace(".", ","),
        "image_f1": str(facts["per_image_macro_f1"]).replace(".", ","),
        "route_errors": "128 erros de rota",
        "bundle": manifest["bundle_id"],
        "metrics_hash": _sha256(comparison_path),
        "research_only": "foram aprovados para uso clínico",
        "test_locked": "test_accessed=false",
    }
    missing = sorted(key for key, fragment in required_fragments.items() if fragment not in report)
    if missing:
        raise ValueError("report_reconciliation_failed:" + ",".join(missing))
    if facts != {
        "images": 963,
        "ids": 12,
        "bases": 10,
        "binary_correct": 10,
        "binary_macro_f1": 0.7777777777777777,
        "benign_correct": 7,
        "benign_macro_f1": 0.5222222222222223,
        "malignant_correct": 8,
        "malignant_macro_f1": 0.5138888888888888,
        "routed_correct": 6,
        "routed_macro_f1": 0.4047619047619047,
        "per_image_accuracy": 0.3572170301142264,
        "per_image_macro_f1": 0.2652329964864888,
        "route_errors": 128,
    }:
        raise ValueError("structured_metrics_changed")
    return {
        "status": "passed",
        "report": str(report_path.resolve()),
        "bundle_id": manifest["bundle_id"],
        "comparison_sha256": _sha256(comparison_path),
        "facts": facts,
        "missing_fragments": [],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--release", type=Path, default=RELEASE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.report, args.release)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
