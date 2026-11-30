# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Architecture fitness functions: the layering of docs/ARCHITECTURE-VIEWS.md, checked on every change."""

import ast
import subprocess
import sys
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover - 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "seamwise"
ENGINE = (
    "calibration",
    "collision",
    "errors",
    "hybrid",
    "matrices",
    "model",
    "monitoring",
    "pilot",
    "reference",
    "response",
    "ruleset",
    "serialization",
    "sizing",
    "running_case",
)
OUTER = (
    "api",
    "cli",
    "security",
    "ai",
    "knowledge",
    "feeds",
    "viewer",
    "panel",
    "fastapi",
    "cryptography",
    "jwt",
    "httpx",
    "uvicorn",
)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level:  # relative: first component inside the package
                found.add(mod.split(".")[0] if mod else "")
            else:
                found.add(mod.split(".")[0])
    return found


def test_engine_never_depends_on_outer_layers():
    for name in ENGINE:
        bad = _imports(PKG / f"{name}.py") & set(OUTER)
        assert not bad, f"engine module {name} imports {bad}"


def test_security_and_ai_never_change_engine_decisions():
    # the security layer and the AI layer may read engine types but never import the sizing/collision deciders
    for sub in ("security", "ai", "knowledge", "feeds"):
        for f in (PKG / sub).glob("*.py"):
            imported = _imports(f)
            assert not imported & {"sizing", "collision", "hybrid"} or f.name == "compare.py", f
    # compare.py only reads pilot statistics
    assert "sizing" not in _imports(PKG / "ai" / "compare.py")


def test_core_has_zero_runtime_dependencies():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert meta["project"]["dependencies"] == []


def test_core_runs_without_optional_packages():
    code = (
        "import sys\n"
        "for m in ('fastapi','cryptography','jwt','httpx','uvicorn'): sys.modules[m] = None\n"
        "import seamwise\n"
        "from seamwise import running_case as rc\n"
        "assert seamwise.size(rc.C).effective_band == 5\n"
        "from seamwise.cli import main\n"
        "assert main(['ruleset']) == 0\n"
    )
    r = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code], env={"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True
    )
    assert r.returncode == 0, r.stderr
