"""Konfigurator: Arbeitsordner, NSIS-Skript, Installer und PyInstaller-Spec."""

import json
import os
import sys
from types import SimpleNamespace

import pytest

from auslieferung.delivery import DELIVERY_FILE, Delivery, hash_password, load_delivery
from konfigurator import build
from konfigurator.build import (
    BuildError,
    ModuleChoice,
    build_installer,
    nsis_script,
    pool_modules,
    stage,
)

PASSWORD = "Kunde-2026"
POOL = ("mod_percent", "mod_credit", "mod_it", "mod_grades")


def make_dist(root, listed=True):
    app = root / "JustForYou"
    (app / "_internal").mkdir(parents=True)
    (app / "JustForYou.exe").write_bytes(b"exe")
    (app / "_internal" / "base_library.zip").write_bytes(b"lib")
    pool = root / "branchenmodule"
    pool.mkdir()
    for key in POOL:
        (pool / f"{key}.pyc").write_bytes(key.encode())
    if listed:
        listing = [{"key": key, "title": key.removeprefix("mod_").title(), "order": i}
                   for i, key in enumerate(reversed(POOL))]
        (pool / "modules.json").write_text(json.dumps({"modules": listing}), encoding="utf-8")
    return root


def delivery(modules=("mod_percent", "mod_it"), schemes=("blau",)):
    return Delivery(tuple(modules), tuple(schemes), hash_password(PASSWORD, iterations=1_000))


def test_pool_lists_modules_with_titles_in_listed_order(tmp_path):
    dist = make_dist(tmp_path)

    assert pool_modules(dist) == tuple(
        ModuleChoice(key, key.removeprefix("mod_").title()) for key in reversed(POOL)
    )


def test_pool_without_list_uses_file_names(tmp_path):
    dist = make_dist(tmp_path, listed=False)

    assert [choice.title for choice in pool_modules(dist)] == sorted(POOL)


def test_pool_offers_only_modules_whose_file_exists(tmp_path):
    dist = make_dist(tmp_path)
    (dist / "branchenmodule" / "mod_it.pyc").unlink()

    assert "mod_it" not in [choice.key for choice in pool_modules(dist)]


def test_stage_holds_only_the_chosen_modules_and_the_delivery(tmp_path):
    dist = make_dist(tmp_path / "dist")
    app = stage(dist, delivery(), tmp_path / "arbeit")

    assert sorted(path.name for path in (app / "branchenmodule").iterdir()) == [
        "mod_it.pyc",
        "mod_percent.pyc",
    ]
    assert (app / "JustForYou.exe").read_bytes() == b"exe"
    assert (app / "_internal" / "base_library.zip").is_file()
    loaded = load_delivery(app / DELIVERY_FILE)
    assert loaded.modules == ("mod_percent", "mod_it")
    assert loaded.password.matches(PASSWORD)
    assert PASSWORD not in (app / DELIVERY_FILE).read_text(encoding="utf-8")


def test_stage_needs_base_and_chosen_modules(tmp_path):
    with pytest.raises(BuildError, match="JustForYou.exe"):
        stage(tmp_path, delivery(), tmp_path / "arbeit")
    dist = make_dist(tmp_path / "dist")
    (dist / "branchenmodule" / "mod_it.pyc").unlink()
    with pytest.raises(BuildError, match="mod_it"):
        stage(dist, delivery(), tmp_path / "arbeit")


def test_nsis_script_installs_per_user_from_the_stage(tmp_path):
    script = nsis_script(tmp_path / "Ordner$mit Dollar" / "JustForYou", tmp_path / "Setup.exe")

    assert "RequestExecutionLevel user" in script
    assert "$LOCALAPPDATA\\Programs" in script
    assert "Ordner$mit Dollar" in script
    assert "$$" not in script
    assert f'OutFile "{tmp_path / "Setup.exe"}"' in script
    assert "@" not in script.replace("@APP", "").split("Unicode true", 1)[1]
    assert '"$INSTDIR\\${APP_EXE}" --register-modules' in script
    assert 'RMDir /r "$INSTDIR"\n' not in script


def test_build_reports_missing_makensis(tmp_path):
    dist = make_dist(tmp_path / "dist")

    with pytest.raises(BuildError, match="makensis"):
        build_installer(dist, delivery(), tmp_path / "Setup.exe", tmp_path / "fehlt.exe")


def fake_makensis(tmp_path, monkeypatch, returncode=0):
    calls = []
    tool = tmp_path / "makensis.exe"
    tool.write_bytes(b"")

    def run(command, on_line):
        text = build.Path(command[-1]).read_text(encoding="utf-8-sig")
        calls.append(text)
        stage_dir = build.Path(text.split('File /r "', 1)[1].split('\\*"', 1)[0])
        for path in sorted(stage_dir.rglob("*")):
            if path.is_file():
                on_line(f'File: "{path.name}" 1/{path.stat().st_size} bytes\n')
        on_line("Processed 1 file, writing output (x86-unicode):\n")
        output = text.split('OutFile "', 1)[1].split('"', 1)[0]
        if returncode == 0:
            build.Path(output).write_bytes(b"installer")
        return returncode, "Ausgabe\nFehlertext"

    monkeypatch.setattr(build, "run_makensis", run)
    return tool, calls


@pytest.mark.parametrize(
    ("line", "size"),
    [
        ('File: "a.dll" 1000 bytes\n', 1000),
        ('File: "b.pyd" 512/2048 bytes\n', 2048),
        ('File: Descending to: "C:\\x\\"\n', 0),
    ],
)
def test_nsis_file_size_reads_the_original_size(line, size):
    assert build.nsis_file_size(line) == size


def test_progress_runs_from_copying_to_done(tmp_path, monkeypatch):
    dist = make_dist(tmp_path / "dist")
    tool, _calls = fake_makensis(tmp_path, monkeypatch)
    seen = []

    build_installer(dist, delivery(), tmp_path / "Setup.exe", tool, lambda *step: seen.append(step))

    percents = [percent for percent, _text in seen]
    assert percents == sorted(percents)
    assert percents[0] <= build.STAGE_SHARE < build.PACK_SHARE <= percents[-2]
    packing = [percent for percent, text in seen if text == build.PACK_TEXT]
    assert packing[-1] == build.PACK_SHARE
    assert seen[-1] == (100, build.DONE_TEXT)
    texts = [text for _percent, text in seen]
    assert build.STAGE_TEXT in texts and build.PACK_TEXT in texts and build.WRITE_TEXT in texts


def test_build_runs_nsis_and_removes_the_stage(tmp_path, monkeypatch):
    dist = make_dist(tmp_path / "dist")
    tool, calls = fake_makensis(tmp_path, monkeypatch)

    output = build_installer(dist, delivery(), tmp_path / "out" / "Setup.exe", tool)

    assert output.read_bytes() == b"installer"
    stage_dir = calls[0].split('File /r "', 1)[1].split('\\*"', 1)[0]
    assert not os.path.exists(stage_dir)


def test_installer_is_built_locally_and_then_copied(tmp_path, monkeypatch):
    dist = make_dist(tmp_path / "dist")
    tool, calls = fake_makensis(tmp_path, monkeypatch)
    output = tmp_path / "Freigabe$" / "Setup.exe"

    build_installer(dist, delivery(), output, tool)

    out_file = calls[0].split('OutFile "', 1)[1].split('"', 1)[0]
    assert build.Path(out_file).parent != output.parent
    assert output.read_bytes() == b"installer"


def test_unwritable_target_is_reported(tmp_path, monkeypatch):
    dist = make_dist(tmp_path / "dist")
    tool, _calls = fake_makensis(tmp_path, monkeypatch)
    blocker = tmp_path / "keinordner.txt"
    blocker.write_text("x", encoding="utf-8")

    with pytest.raises(BuildError, match="nicht nach"):
        build_installer(dist, delivery(), blocker / "Setup.exe", tool)


def test_build_reports_nsis_errors(tmp_path, monkeypatch):
    dist = make_dist(tmp_path / "dist")
    tool, _calls = fake_makensis(tmp_path, monkeypatch, returncode=1)

    with pytest.raises(BuildError, match="Fehlertext"):
        build_installer(dist, delivery(), tmp_path / "Setup.exe", tool)


REAL_MAKENSIS = os.environ.get(build.MAKENSIS_ENV) or r"H:\tools\nsis\makensis.exe"


@pytest.mark.skipif(not os.path.isfile(REAL_MAKENSIS), reason="NSIS nicht installiert")
def test_real_nsis_builds_an_installer(tmp_path):
    dist = make_dist(tmp_path / "Freigabe$ dist")
    output = tmp_path / "Freigabe$ mit Ümlaut" / "JustForYou-Setup.exe"

    built = build_installer(dist, delivery(), output, build.Path(REAL_MAKENSIS))

    assert built == output
    assert built.stat().st_size > 10_000


KONFIG_SPEC = build.Path(__file__).resolve().parents[2] / "konfigurator.spec"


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
