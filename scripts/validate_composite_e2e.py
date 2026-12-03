"""Validate the composite bundle through the authenticated public HTTP API.

This script is intentionally limited to an already running disposable stack and
an authorized synthetic image.  It never reads the frozen test split.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _assert_probability_map(name: str, values: dict[str, float]) -> None:
    if not values or any(not math.isfinite(value) or value < 0 or value > 1 for value in values.values()):
        raise AssertionError(f"{name} is not a finite probability map")
    if not math.isclose(sum(values.values()), 1.0, abs_tol=1e-6):
        raise AssertionError(f"{name} does not sum to one")


def _image_evidence(payload: str) -> dict[str, object]:
    decoded = base64.b64decode(payload, validate=True)
    if not decoded.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError("heatmap is not a PNG")
    return {"bytes": len(decoded), "sha256": _sha256(decoded)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token", default="dev-token")
    parser.add_argument("--image-id", type=int, default=1)
    parser.add_argument("--llm-version", default="v1")
    parser.add_argument("--timeout-seconds", type=float, default=120)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pdf-output", type=Path, required=True)
    args = parser.parse_args()

    headers = {"Authorization": f"Bearer {args.token}"}
    started = time.perf_counter()
    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        ready = client.get("/ready")
        ready.raise_for_status()
        versions_response = client.get("/api/v1/model-versions", headers=headers)
        versions_response.raise_for_status()
        versions = versions_response.json()
        active = versions["active_pre_diagnosis_version"]
        selected = next(item for item in versions["pre_diagnosis_versions"] if item["version"] == active)
        if not selected["available"] or not selected.get("bundle_id"):
            raise AssertionError("active composite bundle is not available")

        created = client.post(
            "/api/v1/laudo",
            headers=headers,
            json={
                "image_id": args.image_id,
                "model": {"pre_diagnosis_version": active, "llm_version": args.llm_version},
            },
        )
        if created.status_code != 202:
            raise AssertionError(f"report creation failed: {created.status_code} {created.text}")
        report_id = created.json()["laudo_id"]

        deadline = time.monotonic() + args.timeout_seconds
        while True:
            response = client.get(f"/api/v1/laudo/{report_id}", headers=headers)
            if response.status_code == 200:
                report = response.json()
                break
            if response.status_code != 202:
                raise AssertionError(f"report polling failed: {response.status_code} {response.text}")
            if time.monotonic() >= deadline:
                raise TimeoutError(f"report {report_id} did not finish")
            time.sleep(1.1)

        if report["status"] != "finish":
            raise AssertionError(f"report finished with {report['status']}")
        if report["route"] not in {"benigno", "maligno"}:
            raise AssertionError("invalid route")
        if report["classification"] != report["final_class"]:
            raise AssertionError("classification and final_class differ")
        if report["branch_scores"] != report["class_scores"]:
            raise AssertionError("branch_scores and class_scores differ")
        _assert_probability_map("binary_scores", report["binary_scores"])
        _assert_probability_map("branch_scores", report["branch_scores"])
        if report["model"].get("bundle_id") != selected["bundle_id"]:
            raise AssertionError("bundle provenance differs from registry")
        if "não substitui avaliação profissional" not in report["report"].lower():
            raise AssertionError("research warning is missing")
        if "diagnóstico definitivo" in report["report"].lower():
            raise AssertionError("report overclaims a definitive diagnosis")

        binary_map = _image_evidence(report["binary_heatmap_base64"])
        branch_map = _image_evidence(report["heatmap_base64"])
        for name in ("binary_heatmap_features", "heatmap_features"):
            if report[name]["status"] != "available" or report[name]["method"] != "grad_cam":
                raise AssertionError(f"{name} is not an available Grad-CAM")

        pdf_response = client.get(f"/api/v1/laudo/{report_id}/pre-laudo.pdf", headers=headers)
        pdf_response.raise_for_status()
        if not pdf_response.content.startswith(b"%PDF-"):
            raise AssertionError("PDF endpoint did not return a PDF")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.pdf_output.parent.mkdir(parents=True, exist_ok=True)
    args.pdf_output.write_bytes(pdf_response.content)
    evidence = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "authorized synthetic image; frozen test split not accessed",
        "test_accessed": False,
        "base_url": args.base_url,
        "image_id": args.image_id,
        "report_id": report_id,
        "elapsed_seconds": time.perf_counter() - started,
        "ready": ready.json(),
        "active_registry_entry": selected,
        "result": {
            "status": report["status"],
            "route": report["route"],
            "classification": report["classification"],
            "final_class": report["final_class"],
            "confidence": report["confidence"],
            "binary_scores": report["binary_scores"],
            "branch_scores": report["branch_scores"],
            "model": report["model"],
            "binary_heatmap": binary_map,
            "branch_heatmap": branch_map,
            "binary_heatmap_features": report["binary_heatmap_features"],
            "branch_heatmap_features": report["heatmap_features"],
            "report": report["report"],
        },
        "pdf": {"bytes": len(pdf_response.content), "sha256": _sha256(pdf_response.content)},
    }
    args.output.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report_id": report_id, "route": report["route"], "class": report["classification"], "bundle_id": selected["bundle_id"], "pdf_sha256": evidence["pdf"]["sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
