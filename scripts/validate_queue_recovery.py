"""Two-phase proof that queued reports survive a worker restart."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx


def _write(path: Path, value: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("create", "finish"))
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token", default="dev-token")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout-seconds", type=float, default=120)
    args = parser.parse_args()
    headers = {"Authorization": f"Bearer {args.token}"}

    if args.phase == "create":
        with httpx.Client(base_url=args.base_url, timeout=15) as client:
            response = client.post(
                "/api/v1/laudo",
                headers=headers,
                json={
                    "image_id": 1,
                    "model": {
                        "pre_diagnosis_version": "breakhis-three-model-v3",
                        "llm_version": "v1",
                    },
                },
            )
            if response.status_code != 202:
                raise AssertionError(f"create failed: {response.status_code} {response.text}")
            report_id = response.json()["laudo_id"]
            pending = client.get(f"/api/v1/laudo/{report_id}", headers=headers)
            if pending.status_code != 202 or pending.json()["status"] != "proc":
                raise AssertionError(f"report was not pending: {pending.status_code} {pending.text}")
        evidence = {
            "schema_version": 1,
            "test_accessed": False,
            "scope": "authorized synthetic image",
            "report_id": report_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status_while_worker_stopped": "proc",
        }
        _write(args.output, evidence)
        print(json.dumps(evidence))
        return 0

    evidence = json.loads(args.output.read_text(encoding="utf-8"))
    deadline = time.monotonic() + args.timeout_seconds
    with httpx.Client(base_url=args.base_url, timeout=15) as client:
        while True:
            response = client.get(f"/api/v1/laudo/{evidence['report_id']}", headers=headers)
            if response.status_code == 200:
                result = response.json()
                break
            if response.status_code != 202:
                raise AssertionError(f"poll failed: {response.status_code} {response.text}")
            if time.monotonic() >= deadline:
                raise TimeoutError("queued report did not finish after worker restart")
            time.sleep(1.1)
    if result["status"] != "finish" or result["model"].get("bundle_id") != "breakhis-three-model-v3-20261129":
        raise AssertionError("recovered report has invalid terminal state or provenance")
    evidence.update(
        {
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "status_after_worker_restart": result["status"],
            "route": result["route"],
            "classification": result["classification"],
            "bundle_id": result["model"]["bundle_id"],
        }
    )
    _write(args.output, evidence)
    print(json.dumps(evidence))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
