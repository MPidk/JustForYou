"""Konfigurator: Arbeitsordner, NSIS-Skript, Installer und Fenster."""

import json
import os
import subprocess

import pytest
from PyQt6 import QtCore, QtWidgets

from auslieferung.delivery import DELIVERY_FILE, Delivery, hash_password, load_delivery
from konfigurator import build, configurator
from konfigurator.build import (
    BuildError,
    ModuleChoice,
    build_installer,
    nsis_script,
    pool_modules,
    stage,
)
from konfigurator.configurator import ConfiguratorWindow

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
    assert "Ordner$$mit Dollar" in script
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

    def run(command, **_kwargs):
        text = build.Path(command[-1]).read_text(encoding="utf-8-sig")
        calls.append(text)
        output = text.split('OutFile "', 1)[1].split('"', 1)[0]
        if returncode == 0:
            build.Path(output).write_bytes(b"installer")
        return subprocess.CompletedProcess(command, returncode, "Ausgabe", "Fehlertext")

    monkeypatch.setattr(build.subprocess, "run", run)
    return tool, calls


def test_build_runs_nsis_and_removes_the_stage(tmp_path, monkeypatch):
    dist = make_dist(tmp_path / "dist")
    tool, calls = fake_makensis(tmp_path, monkeypatch)

    output = build_installer(dist, delivery(), tmp_path / "out" / "Setup.exe", tool)

    assert output.read_bytes() == b"installer"
    stage_dir = calls[0].split('File /r "', 1)[1].split('\\*"', 1)[0]
    assert not os.path.exists(stage_dir)


def test_build_reports_nsis_errors(tmp_path, monkeypatch):
    dist = make_dist(tmp_path / "dist")
    tool, _calls = fake_makensis(tmp_path, monkeypatch, returncode=1)

    with pytest.raises(BuildError, match="Fehlertext"):
        build_installer(dist, delivery(), tmp_path / "Setup.exe", tool)


REAL_MAKENSIS = os.environ.get(build.MAKENSIS_ENV) or r"H:\tools\nsis\makensis.exe"


@pytest.mark.skipif(not os.path.isfile(REAL_MAKENSIS), reason="NSIS nicht installiert")
def test_real_nsis_builds_an_installer(tmp_path):
    dist = make_dist(tmp_path / "dist")
    output = tmp_path / "Ausgabe mit Ümlaut" / "JustForYou-Setup.exe"

    built = build_installer(dist, delivery(), output, build.Path(REAL_MAKENSIS))

    assert built == output.resolve()
    assert built.stat().st_size > 10_000


@pytest.fixture(scope="module")
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def window(qt_app, tmp_path):
    dist = make_dist(tmp_path / "dist")
    tool = tmp_path / "makensis.exe"
    tool.write_bytes(b"")
    created = ConfiguratorWindow(dist, tool)
    created.le_output.setText(str(tmp_path / "Setup.exe"))
    created.show()
    yield created
    created.close()
    created.deleteLater()


def fill(window, modules=("mod_percent",), schemes=("blau",), password=PASSWORD, repeat=None):
    for key in modules:
        window.module_boxes[key].setChecked(True)
    for key in schemes:
        window.scheme_boxes[key].setChecked(True)
    window.le_password.setText(password)
    window.le_password_confirm.setText(password if repeat is None else repeat)


def test_window_offers_pool_modules_and_all_schemes(window):
    assert list(window.module_boxes) == list(reversed(POOL))
    assert all(box.isVisible() for box in window.module_boxes.values())
    assert len(window.scheme_boxes) == 10
    assert window.le_makensis.text().endswith("makensis.exe")


def test_at_most_three_modules_can_be_ticked(window):
    for key in ("mod_percent", "mod_credit", "mod_it"):
        window.module_boxes[key].setChecked(True)

    assert window.module_boxes["mod_grades"].isEnabled() is False
    window.module_boxes["mod_it"].setChecked(False)
    assert window.module_boxes["mod_grades"].isEnabled() is True


def test_at_most_four_schemes_and_click_order_counts(window):
    for key in ("rot", "orange", "blau", "gruen"):
        window.scheme_boxes[key].setChecked(True)

    assert window.chosen_schemes() == ("rot", "orange", "blau", "gruen")
    assert window.scheme_boxes["pink"].isEnabled() is False
    window.scheme_boxes["rot"].setChecked(False)
    assert window.chosen_schemes() == ("orange", "blau", "gruen")
    assert window.scheme_boxes["pink"].isEnabled() is True


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"modules": ()}, "1 bis 3 Branchenmodule"),
        ({"schemes": ()}, "1 bis 4"),
        ({"password": "abc"}, "mindestens 4 Zeichen"),
        ({"repeat": "anders"}, "stimmen nicht überein"),
    ],
)
def test_problems_are_shown_and_nothing_is_built(window, monkeypatch, changes, message):
    started = []
    monkeypatch.setattr(configurator, "build_installer", lambda *args: started.append(args))
    fill(window, **changes)

    assert window.start_build() is False
    assert message in window.lbl_status.text()
    assert window.lbl_status.property("state") == "error"
    assert started == []


def wait_for(condition):
    for _ in range(200):
        QtWidgets.QApplication.processEvents()
        if condition():
            return
        QtCore.QThread.msleep(10)
    raise AssertionError("Hintergrundaufgabe nicht fertig")


def test_build_runs_in_background_with_the_hashed_password(window, monkeypatch, tmp_path):
    received = []

    def fake_build(dist, chosen, output, makensis):
        received.append((dist, chosen, output, makensis))
        return output

    monkeypatch.setattr(configurator, "build_installer", fake_build)
    fill(window, modules=("mod_it", "mod_percent"), schemes=("gruen", "orange"))

    assert window.start_build() is True
    assert window.le_password.text() == ""
    wait_for(lambda: window.task is None)

    dist, chosen, output, makensis = received[0]
    assert chosen.modules == ("mod_it", "mod_percent")
    assert chosen.schemes == ("gruen", "orange")
    assert chosen.password.matches(PASSWORD)
    assert output == tmp_path / "Setup.exe"
    assert "Installer erstellt" in window.lbl_status.text()
    assert window.btn_build.isEnabled()


def test_build_errors_are_shown(window, monkeypatch):
    def failing(*_args):
        raise BuildError("NSIS meldet einen Fehler")

    monkeypatch.setattr(configurator, "build_installer", failing)
    fill(window)

    window.start_build()
    wait_for(lambda: window.task is None)

    assert "NSIS meldet einen Fehler" in window.lbl_status.text()
    assert window.lbl_status.property("state") == "error"


def test_empty_pool_is_reported(qt_app, tmp_path):
    created = ConfiguratorWindow(tmp_path / "leer", tmp_path / "makensis.exe")
    try:
        assert created.module_boxes == {}
        assert "keine Branchenmodule" in created.lbl_status.text()
    finally:
        created.deleteLater()
