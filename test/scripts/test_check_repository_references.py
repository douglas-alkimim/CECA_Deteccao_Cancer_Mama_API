from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "check_repository_references.py"
SPEC = importlib.util.spec_from_file_location("check_repository_references", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_detects_missing_local_link_and_internal_import(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "README.md").write_text("[missing](docs/nope.md)\n", encoding="utf-8")
    (tmp_path / "src" / "example.py").write_text("from src.missing import Value\n", encoding="utf-8")
    result = MODULE.run(tmp_path)
    assert result["ok"] is False
    assert result["broken_markdown_links"][0]["target"] == "docs/nope.md"
    assert result["missing_internal_imports"][0]["module"] == "src.missing"


def test_accepts_existing_local_link_and_module(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("[module](src/module.py)\n", encoding="utf-8")
    result = MODULE.run(tmp_path)
    assert result["ok"] is True

