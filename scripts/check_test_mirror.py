#!/usr/bin/env python3
"""Audit the architecture's mandatory src/ to test/ file mirror."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]


def sourceFiles(root: Path) -> list[Path]:
    return sorted(
        path.relative_to(root / "src")
        for path in (root / "src").rglob("*.py")
        if "__pycache__" not in path.parts
    )


def expectedTestPath(relative_source: Path) -> Path:
    return Path("test") / relative_source.parent / f"test_{relative_source.name}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root (defaults to this script's repository)")
    args = parser.parse_args()
    root = args.root.resolve()
    sources = sourceFiles(root)
    missing = [(source, expectedTestPath(source)) for source in sources if not (root / expectedTestPath(source)).is_file()]

    print(f"Repository: {root}")
    print("Rule: every Python file under src/ has test/<same path>/test_<source filename>.")
    print(f"Source files audited: {len(sources)}")
    print(f"Mirrors present: {len(sources) - len(missing)}")
    print(f"Mirrors missing: {len(missing)}")
    for source, target in missing:
        print(f"MISSING {source.as_posix()} -> {target.as_posix()}")
    if missing:
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
