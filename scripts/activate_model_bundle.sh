#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
action="${1:-}"
bundle_root="${MODEL_BUNDLE_ROOT:-$repo/.runtime/model-bundles}"

case "$action" in
  activate)
    test "$#" -eq 2
    PYTHONPATH="$repo" python "$repo/scripts/manage_model_bundle.py" activate "$2" --root "$bundle_root"
    ;;
  rollback)
    test "$#" -eq 1
    PYTHONPATH="$repo" python "$repo/scripts/manage_model_bundle.py" rollback --root "$bundle_root"
    ;;
  *)
    echo "usage: $0 activate <bundle-id> | rollback" >&2
    exit 2
    ;;
esac
