"""PyInstaller-Spec des Konfigurators (konfigurator.spec): Basis, Pool und NSIS in einer .exe."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

KONFIG_SPEC = Path(__file__).resolve().parents[1] / "konfigurator.spec"


def make_dist(root):
    (root / "JustForYou").mkdir(parents=True)
    (root / "JustForYou" / "JustForYou.exe").write_bytes(b"exe")
    (root / "branchenmodule").mkdir()
    return root


def run_spec(tmp_path, monkeypatch, nsis):
    dist = make_dist(tmp_path / "dist")
    if nsis is None:
        monkeypatch.delenv("JFY_NSIS_DIR", raising=False)
    else:
        monkeypatch.setenv("JFY_NSIS_DIR", str(nsis))
    monkeypatch.delenv("JFY_MAKENSIS", raising=False)
    monkeypatch.setattr(sys, "path", list(sys.path))
    calls = {}

    def recorder(name):
        def record(*args, **kwargs):
            calls[name] = (args, kwargs)
            return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

        return record

    namespace = {"SPECPATH": str(KONFIG_SPEC.parent), "DISTPATH": str(dist),
                 "__name__": "konfigurator_spec"}
    namespace.update({name: recorder(name) for name in ("Analysis", "PYZ", "EXE")})
    exec(compile(KONFIG_SPEC.read_text(encoding="utf-8"), str(KONFIG_SPEC), "exec"), namespace)
    return dist, calls


def test_konfigurator_spec_bundles_base_pool_and_nsis(tmp_path, monkeypatch):
    nsis = tmp_path / "nsis"
    (nsis / "Stubs").mkdir(parents=True)
    (nsis / "Docs").mkdir()
    (nsis / "makensis.exe").write_bytes(b"")
    dist, calls = run_spec(tmp_path, monkeypatch, nsis)

    datas = calls["Analysis"][1]["datas"]
    targets = {target for _source, target in datas}
    assert {"JustForYou", "branchenmodule", "nsis", "nsis/Stubs", "konfigurator/ui"} <= targets
    assert "nsis/Docs" not in targets
    assert (str(dist / "JustForYou"), "JustForYou") in datas
    assert calls["Analysis"][1]["excludes"] == ["branchenmodule"]
    assert calls["EXE"][1]["name"] == "JustForYou-Konfigurator"
    assert calls["EXE"][1]["console"] is False


def test_konfigurator_spec_needs_nsis(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="NSIS fehlt"):
        run_spec(tmp_path, monkeypatch, None)
