"""Run real composite inference on the three frozen validation reference images."""

from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import json
import os
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from src.config.CompositeBundleLoader import CompositeBundleLoader
from src.drivers.inference_driver.ImpleCompositeInferenceDriver import ImpleCompositeInferenceDriver
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO


def _memory() -> dict:
    status = Path("/proc/self/status")
    if status.exists():
        values = {}
        for line in status.read_text().splitlines():
            if line.startswith(("VmRSS:", "VmHWM:")):
                key, value, _unit = line.split()
                values[key.rstrip(":")] = int(value) * 1024
        return {"rss_bytes": values.get("VmRSS"), "peak_rss_bytes": values.get("VmHWM")}
    if os.name == "nt":
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
        psapi.GetProcessMemoryInfo.restype = ctypes.c_int
        process = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
            return {"rss_bytes": counters.WorkingSetSize, "peak_rss_bytes": counters.PeakWorkingSetSize}
    return {"rss_bytes": None, "peak_rss_bytes": None}


def _validation_root(prepared: Path, target: Path) -> Path:
    bundle_id = next((prepared / "versions").iterdir()).name
    source_bundle = prepared / "versions" / bundle_id
    destination = target / "versions" / bundle_id
    manifest = json.loads((source_bundle / "manifest.json").read_text(encoding="utf-8"))
    destination.mkdir(parents=True)
    shutil.copyfile(source_bundle / "manifest.json", destination / "manifest.json")
    for component in manifest["components"]:
        relative = Path(component["checkpoint_path"])
        output = destination / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        os.link(source_bundle / relative, output)
    (target / "registry").mkdir(parents=True)
    registry_source = prepared / "registry" / f"{bundle_id}.json"
    registry_target = target / "registry" / registry_source.name
    shutil.copyfile(registry_source, registry_target)
    manifest_hash = hashlib.sha256((destination / "manifest.json").read_bytes()).hexdigest()
    marker = {
        "schema_version": 1, "bundle_id": bundle_id, "model_version": manifest["model_version"],
        "manifest_sha256": manifest_hash,
        "registry_sha256": hashlib.sha256(registry_target.read_bytes()).hexdigest(),
    }
    (target / "active.json").write_bytes(CompositeBundleLoader.canonicalBytes(marker))
    return target


def validate(prepared: Path, references: Path, dataset: Path, output: Path) -> dict:
    reference = json.loads(references.read_text(encoding="utf-8"))
    if reference.get("source_split") != "val" or reference.get("test_accessed") is not False:
        raise ValueError("reference vectors are not frozen validation-only evidence")
    output.mkdir(parents=True, exist_ok=True)
    before = _memory()
    with tempfile.TemporaryDirectory(prefix="bundle-validation-", dir=output) as temp:
        validation_root = _validation_root(prepared.resolve(strict=True), Path(temp))
        load_started = time.perf_counter()
        driver = ImpleCompositeInferenceDriver(validation_root, device="cpu")
        load_seconds = time.perf_counter() - load_started
        after_load = _memory()
        snapshot = driver.getModelSnapshot()
        observations, durations = [], []
        for vector in reference["vectors"]:
            image = dataset / Path(vector["source_image_path"])
            if hashlib.sha256(image.read_bytes()).hexdigest() != vector["source_image_sha256"]:
                raise ValueError("reference image hash mismatch")
            callbacks = []
            started = time.perf_counter()
            result = driver.runInference(RunInferenceDriverDTO(
                image_path=str(image), model_version=reference["model_version"], model_snapshot=snapshot,
            ), on_heatmap_start=lambda: callbacks.append(True))
            duration = time.perf_counter() - started
            durations.append(duration)
            if len(callbacks) != 1 or result.route != vector["expected_route"] or result.final_class != vector["expected_final_class"]:
                raise AssertionError(f"route/class mismatch: {vector['fixture_id']}")
            tolerance = reference["tolerances"]
            for actual_scores, expected_scores in ((result.binary_scores, vector["binary_scores"]),
                                                    (result.branch_scores, vector["branch_scores"])):
                if set(actual_scores) != set(expected_scores):
                    raise AssertionError("score class order mismatch")
                for key, expected in expected_scores.items():
                    actual = actual_scores[key]
                    allowed = tolerance["score_atol"] + tolerance["score_rtol"] * abs(expected)
                    if abs(actual - expected) > allowed:
                        raise AssertionError(f"score drift {vector['fixture_id']} {key}: {actual} != {expected}")
            if not result.binary_heatmap_base64 or not result.heatmap_base64:
                raise AssertionError("both real Grad-CAM maps are required for reference fixtures")
            observations.append({
                "fixture_id": vector["fixture_id"], "route": result.route, "final_class": result.final_class,
                "binary_scores": result.binary_scores, "branch_scores": result.branch_scores,
                "binary_map_sha256": hashlib.sha256(base64.b64decode(result.binary_heatmap_base64)).hexdigest(),
                "branch_map_sha256": hashlib.sha256(base64.b64decode(result.heatmap_base64)).hexdigest(),
                "binary_map_status": result.binary_heatmap_features["status"],
                "branch_map_status": result.heatmap_features["status"], "duration_seconds": duration,
            })
        after_inference = _memory()
        del driver
    sorted_durations = sorted(durations)
    p95 = sorted_durations[min(len(sorted_durations) - 1, int(0.95 * len(sorted_durations)))]
    result = {
        "schema_version": 1, "split": "val", "test_accessed": False,
        "bundle_id": reference["bundle_id"], "model_version": reference["model_version"],
        "reference_count": len(observations), "load_seconds": load_seconds,
        "latency_seconds": {"values": durations, "p95_nearest_rank": p95,
                            "sample_limit": "n=3 frozen reference fixtures; not a production capacity study"},
        "memory": {"before": before, "after_load": after_load, "after_inference": after_inference},
        "observations": observations,
        "limitations": ["CPU host measurement", "Validation fixtures only", "No test images accessed"],
    }
    (output / "runtime-parity.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", type=Path, default=Path(".runtime/model-bundles"))
    parser.add_argument("--references", type=Path, default=Path("test/fixtures/breakhis_composite/reference-vectors-v1.json"))
    parser.add_argument("--dataset", type=Path, default=Path("docs/research"))
    parser.add_argument("--output", type=Path, default=Path(".runtime/validation/composite"))
    args = parser.parse_args()
    result = validate(args.prepared, args.references, args.dataset, args.output)
    print(json.dumps({"references": result["reference_count"], "load_seconds": result["load_seconds"],
                      "p95_seconds": result["latency_seconds"]["p95_nearest_rank"],
                      "peak_rss_bytes": result["memory"]["after_inference"]["peak_rss_bytes"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
