"""PyInstaller-Spec der Basis (justforyou.spec): Basis ohne Branchenmodule, Module als Pool."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

from modulregister.registry import MODULES_ENV

SPEC_FILE = Path(__file__).resolve().parents[1] / "justforyou.spec"

PLAN_MODULES = {
    "mod_percent": "Prozentrechnung",
    "mod_credit": "Kreditberechnung",
    "mod_mathfunctions": "Mathematische Funktionen",
    "mod_grades": "Schule",
    "mod_it": "Informationstechnik",
    "mod_finance": "Finanzrechner",
}


def test_exe_spec_builds_a_base_without_branch_modules(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv(MODULES_ENV, raising=False)
    monkeypatch.setattr(sys, "path", list(sys.path))
    calls = {}

    def recorder(name):
        def record(*_args, **kwargs):
            calls[name] = kwargs
            return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

        return record

    namespace = {
        "SPECPATH": str(SPEC_FILE.parent),
        "DISTPATH": str(tmp_path / "dist"),
        "__name__": "justforyou_spec",
    }
    namespace.update({name: recorder(name) for name in ("Analysis", "PYZ", "EXE", "COLLECT")})
    exec(compile(SPEC_FILE.read_text(encoding="utf-8"), str(SPEC_FILE), "exec"), namespace)

    analysis = calls["Analysis"]
    assert sorted(analysis["excludes"]) == sorted(f"branchenmodule.{key}" for key in PLAN_MODULES)
    hidden = analysis["hiddenimports"]
    assert not any(name.startswith("branchenmodule") for name in hidden)
    assert {"json", "urllib.request", "grundrechner.mod_calcbase"} <= set(hidden)
    pool = tmp_path / "dist" / "branchenmodule"
    assert sorted(path.stem for path in pool.glob("*.pyc")) == sorted(PLAN_MODULES)
    assert namespace["MODULE_POOL"] == sorted(f"{key}.pyc" for key in PLAN_MODULES)
    listing = json.loads((pool / "modules.json").read_text(encoding="utf-8"))["modules"]
    assert {item["key"]: item["title"] for item in listing} == PLAN_MODULES
