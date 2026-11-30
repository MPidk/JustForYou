import json
import os
import sys
from pathlib import Path

import pytest

from auslieferung.delivery import DELIVERY_FILE, Delivery, hash_password, load_delivery
from konfigurator import build
from konfigurator.build import (
    MAKENSIS_ENV,
    BuildError,
    ModuleChoice,
    build_installer,
    check_dist,
    default_dist,
    default_makensis,
    is_bundled,
    nsis_file_size,
    nsis_script,
    pool_modules,
    run_makensis,
    stage,
)

PASSWORD = "Kunde-2026"
POOL = ("mod_percent", "mod_credit", "mod_it", "mod_grades")
REAL_MAKENSIS = os.environ.get(MAKENSIS_ENV) or r"H:\tools\nsis\makensis.exe"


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
        listing = [
            {"key": key, "title": key.removeprefix("mod_").title(), "order": i}
            for i, key in enumerate(reversed(POOL))
        ]
        (pool / "modules.json").write_text(json.dumps({"modules": listing}), encoding="utf-8")
    return root


def delivery(modules=("mod_percent", "mod_it"), schemes=("blau",)):
    return Delivery(tuple(modules), tuple(schemes), hash_password(PASSWORD, iterations=1_000))


def fake_makensis(tmp_path, monkeypatch, returncode=0):
    calls = []
    tool = tmp_path / "makensis.exe"
    tool.write_bytes(b"")

    def run(command, on_line):
        text = Path(command[-1]).read_text(encoding="utf-8-sig")
        calls.append(text)
        stage_dir = Path(text.split('File /r "', 1)[1].split('\\*"', 1)[0])
        for path in sorted(stage_dir.rglob("*")):
            if path.is_file():
                on_line(f'File: "{path.name}" 1/{path.stat().st_size} bytes\n')
        on_line('Output: "Setup.exe"\n')
        on_line("Processed 1 file, writing output (x86-unicode):\n")
        output = text.split('OutFile "', 1)[1].split('"', 1)[0]
        if returncode == 0:
            Path(output).write_bytes(b"installer")
        return returncode, "Ausgabe\nFehlertext"

    monkeypatch.setattr(build, "run_makensis", run)
    return tool, calls


@pytest.fixture
def konfigurator_exe(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.delenv(MAKENSIS_ENV, raising=False)
    return tmp_path


def test_is_bundled_should_follow_frozen_flag_of_konfigurator_exe(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert is_bundled() is False
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert is_bundled() is True


def test_default_dist_should_be_unpacked_folder_in_konfigurator_exe(konfigurator_exe):
    assert default_dist() == konfigurator_exe


def test_default_dist_should_fall_back_to_exe_folder_without_unpacked_folder(
    konfigurator_exe, monkeypatch
):
    monkeypatch.delattr(sys, "_MEIPASS")
    monkeypatch.setattr(sys, "executable", str(konfigurator_exe / "Konfigurator.exe"))
    assert default_dist() == konfigurator_exe.resolve()


def test_default_dist_should_be_dist_folder_of_project_from_source(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert default_dist() == Path(build.__file__).resolve().parents[2] / "dist"


def test_default_makensis_should_prefer_environment_variable(konfigurator_exe, monkeypatch):
    monkeypatch.setenv(MAKENSIS_ENV, r"C:\nsis\makensis.exe")
    assert default_makensis() == Path(r"C:\nsis\makensis.exe")


def test_default_makensis_should_use_nsis_bundled_in_konfigurator_exe(konfigurator_exe):
    (konfigurator_exe / "nsis").mkdir()
    (konfigurator_exe / "nsis" / "makensis.exe").write_bytes(b"")
    assert default_makensis() == konfigurator_exe / "nsis" / "makensis.exe"


def test_default_makensis_should_search_path_without_bundled_nsis(konfigurator_exe, monkeypatch):
    monkeypatch.setattr(build.shutil, "which", lambda name: rf"C:\Tools\{name}.exe")
    assert default_makensis() == Path(r"C:\Tools\makensis.exe")


def test_default_makensis_should_be_none_when_nsis_not_found(konfigurator_exe, monkeypatch):
    monkeypatch.setattr(build.shutil, "which", lambda _name: None)
    assert default_makensis() is None


def test_pool_modules_should_list_titles_in_order_of_module_list(tmp_path):
    erwartet = tuple(ModuleChoice(key, key.removeprefix("mod_").title()) for key in reversed(POOL))
    assert pool_modules(make_dist(tmp_path)) == erwartet


def test_pool_modules_should_use_file_names_without_module_list(tmp_path):
    dist = make_dist(tmp_path, listed=False)
    assert [choice.title for choice in pool_modules(dist)] == sorted(POOL)


def test_pool_modules_should_offer_only_modules_whose_file_exists(tmp_path):
    dist = make_dist(tmp_path)
    (dist / "branchenmodule" / "mod_it.pyc").unlink()
    assert "mod_it" not in [choice.key for choice in pool_modules(dist)]


def test_check_dist_throws_build_error_when_base_missing(tmp_path):
    with pytest.raises(BuildError, match="JustForYou.exe"):
        check_dist(tmp_path)


def test_check_dist_throws_build_error_when_module_pool_missing(tmp_path):
    dist = make_dist(tmp_path)
    for datei in (dist / "branchenmodule").iterdir():
        datei.unlink()
    (dist / "branchenmodule").rmdir()
    with pytest.raises(BuildError, match="Modulpool"):
        check_dist(dist)


def test_stage_should_hold_base_chosen_modules_and_delivery_without_password(tmp_path):
    app = stage(make_dist(tmp_path / "dist"), delivery(), tmp_path / "arbeit")

    assert sorted(path.name for path in (app / "branchenmodule").iterdir()) == [
        "mod_it.pyc",
        "mod_percent.pyc",
    ]
    assert (app / "JustForYou.exe").read_bytes() == b"exe"
    assert (app / "_internal" / "base_library.zip").is_file()
    geliefert = load_delivery(app / DELIVERY_FILE)
    assert geliefert.modules == ("mod_percent", "mod_it")
    assert geliefert.password.matches(PASSWORD)
    assert PASSWORD not in (app / DELIVERY_FILE).read_text(encoding="utf-8")


def test_stage_should_replace_module_folder_contained_in_base(tmp_path):
    dist = make_dist(tmp_path / "dist")
    (dist / "JustForYou" / "branchenmodule").mkdir()
    (dist / "JustForYou" / "branchenmodule" / "mod_grades.pyc").write_bytes(b"alt")

    app = stage(dist, delivery(), tmp_path / "arbeit")

    assert not (app / "branchenmodule" / "mod_grades.pyc").exists()


def test_stage_throws_build_error_when_chosen_module_missing_in_pool(tmp_path):
    dist = make_dist(tmp_path / "dist")
    (dist / "branchenmodule" / "mod_it.pyc").unlink()
    with pytest.raises(BuildError, match="fehlen: mod_it"):
        stage(dist, delivery(), tmp_path / "arbeit")


def test_nsis_script_should_install_per_user_from_stage_folder(tmp_path):
    script = nsis_script(tmp_path / "Ordner$mit Dollar" / "JustForYou", tmp_path / "Setup.exe")

    assert "RequestExecutionLevel user" in script
    assert "$LOCALAPPDATA\\Programs" in script
    assert "Ordner$mit Dollar" in script
    assert "$$" not in script
    assert f'OutFile "{tmp_path / "Setup.exe"}"' in script
    assert "@" not in script.replace("@APP", "").split("Unicode true", 1)[1]
    assert '"$INSTDIR\\${APP_EXE}" --register-modules' in script
    assert 'RMDir /r "$INSTDIR"\n' not in script


@pytest.mark.parametrize(
    ("line", "size"),
    [
        ('File: "a.dll" 1000 bytes\n', 1000),
        ('File: "b.pyd" 512/2048 bytes\n', 2048),
        ('File: Descending to: "C:\\x\\"\n', 0),
    ],
)
def test_nsis_file_size_should_read_original_size(line, size):
    assert nsis_file_size(line) == size


def test_run_makensis_should_pass_each_output_line_and_return_exit_code():
    zeilen = []
    befehl = [sys.executable, "-c", "import sys; print('eins'); print('zwei'); sys.exit(3)"]

    code, ausgabe = run_makensis(befehl, zeilen.append)

    assert (code, ausgabe) == (3, "eins\nzwei")
    assert [zeile.strip() for zeile in zeilen] == ["eins", "zwei"]


def test_build_installer_should_report_progress_from_copying_to_done(tmp_path, monkeypatch):
    tool, _calls = fake_makensis(tmp_path, monkeypatch)
    schritte = []

    build_installer(
        make_dist(tmp_path / "dist"), delivery(), tmp_path / "Setup.exe", tool,
        lambda *schritt: schritte.append(schritt),
    )

    prozente = [prozent for prozent, _text in schritte]
    assert prozente == sorted(prozente)
    assert prozente[0] <= build.STAGE_SHARE < build.PACK_SHARE <= prozente[-2]
    packen = [prozent for prozent, text in schritte if text == build.PACK_TEXT]
    assert packen[-1] == build.PACK_SHARE
    assert schritte[-1] == (100, build.DONE_TEXT)
    texte = {text for _prozent, text in schritte}
    assert {build.STAGE_TEXT, build.PACK_TEXT, build.WRITE_TEXT} <= texte


def test_build_installer_should_run_nsis_and_remove_stage_folder(tmp_path, monkeypatch):
    tool, calls = fake_makensis(tmp_path, monkeypatch)

    ziel = tmp_path / "out" / "Setup.exe"

    output = build_installer(make_dist(tmp_path / "dist"), delivery(), ziel, tool)

    assert output.read_bytes() == b"installer"
    stage_dir = calls[0].split('File /r "', 1)[1].split('\\*"', 1)[0]
    assert not os.path.exists(stage_dir)


def test_build_installer_should_build_locally_and_copy_to_target(tmp_path, monkeypatch):
    tool, calls = fake_makensis(tmp_path, monkeypatch)
    output = tmp_path / "Freigabe$" / "Setup.exe"

    build_installer(make_dist(tmp_path / "dist"), delivery(), output, tool)

    out_file = calls[0].split('OutFile "', 1)[1].split('"', 1)[0]
    assert Path(out_file).parent != output.parent
    assert output.read_bytes() == b"installer"


def test_build_installer_throws_build_error_when_makensis_missing(tmp_path):
    with pytest.raises(BuildError, match="makensis"):
        build_installer(
            make_dist(tmp_path / "dist"), delivery(), tmp_path / "Setup.exe", tmp_path / "fehlt.exe"
        )


def test_build_installer_throws_build_error_when_target_not_writable(tmp_path, monkeypatch):
    tool, _calls = fake_makensis(tmp_path, monkeypatch)
    blocker = tmp_path / "keinordner.txt"
    blocker.write_text("x", encoding="utf-8")

    with pytest.raises(BuildError, match="nicht nach"):
        build_installer(make_dist(tmp_path / "dist"), delivery(), blocker / "Setup.exe", tool)


def test_build_installer_throws_build_error_with_nsis_output_when_nsis_fails(
    tmp_path, monkeypatch
):
    tool, _calls = fake_makensis(tmp_path, monkeypatch, returncode=1)

    with pytest.raises(BuildError, match="Code 1(.|\n)*Fehlertext"):
        build_installer(make_dist(tmp_path / "dist"), delivery(), tmp_path / "Setup.exe", tool)


@pytest.mark.skipif(not os.path.isfile(REAL_MAKENSIS), reason="NSIS nicht installiert")
def test_build_installer_should_build_real_installer_with_nsis(tmp_path):
    dist = make_dist(tmp_path / "Freigabe$ dist")
    output = tmp_path / "Freigabe$ mit Ümlaut" / "JustForYou-Setup.exe"

    built = build_installer(dist, delivery(), output, Path(REAL_MAKENSIS))

    assert built == output
    assert built.stat().st_size > 10_000
