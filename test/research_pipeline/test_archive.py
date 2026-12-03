from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
RESEARCH = ROOT / "docs" / "research"


def test_consolidated_research_archive_contract() -> None:
    if not (RESEARCH / "pipeline" / "validate_archive.py").is_file():
        pytest.skip("research archive is intentionally excluded from the runtime image")
    result = subprocess.run(
        [sys.executable, str(RESEARCH / "pipeline" / "validate_archive.py"), "--root", str(RESEARCH)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert '"status": "passed"' in result.stdout
    assert '"weights_in_archive": 0' in result.stdout
