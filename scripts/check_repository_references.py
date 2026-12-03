"""Check local Markdown links and project-internal Python imports without imports."""

from __future__ import annotations

import argparse
import ast
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote


MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
INTERNAL_ROOTS = {"src", "config", "ml", "scripts", "test", "main", "worker", "worker_bootstrap"}
SKIP_PARTS = {".venv", "local-research", "reports", "research-release", ".runtime", ".pytest_cache", "__pycache__"}


def source_files(root: Path, suffix: str) -> list[Path]:
    return sorted(
        path
        for path in root.rglob(f"*{suffix}")
        if not any(part in SKIP_PARTS for part in path.relative_to(root).parts)
    )


def check_markdown(root: Path) -> tuple[int, list[dict[str, object]]]:
    checked = 0
    broken: list[dict[str, object]] = []
    for path in source_files(root, ".md"):
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), start=1):
            for match in MARKDOWN_LINK.finditer(line):
                target = match.group(1).strip().split(maxsplit=1)[0].strip("<>")
                if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                    continue
                clean = unquote(target.split("#", 1)[0])
                checked += 1
                resolved = (path.parent / clean).resolve(strict=False)
                try:
                    resolved.relative_to(root)
                except ValueError:
                    broken.append({"path": path.relative_to(root).as_posix(), "line": line_number, "target": target, "reason": "outside_root"})
                    continue
                if not resolved.exists():
                    broken.append({"path": path.relative_to(root).as_posix(), "line": line_number, "target": target, "reason": "missing"})
    return checked, broken


def module_exists(root: Path, module: str) -> bool:
    parts = module.split(".")
    file_candidate = root.joinpath(*parts).with_suffix(".py")
    package_candidate = root.joinpath(*parts, "__init__.py")
    return file_candidate.is_file() or package_candidate.is_file() or root.joinpath(*parts).is_dir()


def check_imports(root: Path) -> tuple[int, list[dict[str, object]], list[dict[str, object]]]:
    checked = 0
    missing: list[dict[str, object]] = []
    syntax_errors: list[dict[str, object]] = []
    for path in source_files(root, ".py"):
        relative = path.relative_to(root).as_posix()
        import_root = root / "docs" / "research" / "pipeline" if relative.startswith("docs/research/pipeline/") else root
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), filename=relative)
        except SyntaxError as exc:
            syntax_errors.append({"path": relative, "line": exc.lineno, "reason": "syntax_error"})
            continue
        for node in ast.walk(tree):
            modules: list[str] = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = [node.module]
            for module in modules:
                root_name = module.split(".", 1)[0]
                if root_name not in INTERNAL_ROOTS:
                    continue
                checked += 1
                if not module_exists(import_root, module):
                    missing.append({"path": relative, "line": getattr(node, "lineno", None), "module": module})
    return checked, missing, syntax_errors


def run(root: Path) -> dict[str, object]:
    root = root.resolve(strict=True)
    links_checked, broken_links = check_markdown(root)
    imports_checked, missing_imports, syntax_errors = check_imports(root)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "markdown_links_checked": links_checked,
        "broken_markdown_links": broken_links,
        "internal_imports_checked": imports_checked,
        "missing_internal_imports": missing_imports,
        "python_syntax_errors": syntax_errors,
        "ok": not broken_links and not missing_imports and not syntax_errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(args.root)
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

