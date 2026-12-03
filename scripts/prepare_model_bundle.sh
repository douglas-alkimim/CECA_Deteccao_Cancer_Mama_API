#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source_release="${1:-$repo/artifacts/models/breakhis-three-model-v3-20261129}"
bundle_root="${2:-$repo/.runtime/model-bundles}"

PYTHONPATH="$repo" python "$repo/scripts/verify_model_release.py" --release "$source_release"
PYTHONPATH="$repo" python "$repo/scripts/manage_model_bundle.py" prepare \
  --source "$source_release" --root "$bundle_root"
