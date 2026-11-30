"""Konfigurator: Arbeitsordner, NSIS-Skript, Installer und Fenster."""

import json
import os
import sys
from types import SimpleNamespace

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


def test_progress_bar_is_hidden_until_building(window):
    assert window.pgb_build.isHidden()


def test_exe_hides_build_folder_and_nsis_fields(qt_app, monkeypatch, tmp_path):
    dist = make_dist(tmp_path / "dist")
    monkeypatch.setattr(configurator, "is_bundled", lambda: True)
    monkeypatch.setattr(configurator, "default_dist", lambda: dist)
    created = ConfiguratorWindow()
    try:
        assert created.le_dist.isHidden() and created.le_makensis.isHidden()
        assert created.btn_dist.isHidden() and created.btn_makensis.isHidden()
        assert list(created.module_boxes) == list(reversed(POOL))
    finally:
        created.deleteLater()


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

    def fake_build(dist, chosen, output, makensis, progress):
        received.append((dist, chosen, output, makensis))
        progress(50, "Halbzeit")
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
    assert window.pgb_build.isVisible()
    assert window.pgb_build.value() == 100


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


KONFIG_SPEC = build.Path(__file__).resolve().parents[1] / "konfigurator.spec"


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


def add_custom(window, name="Firmenfarben", dark_accent="#00C2A8"):
    window.tab_schemes.setCurrentIndex(1)
    window.le_custom_name.setText(name)
    for color_name, color in (("dark_background", "#101820"), ("dark_accent", dark_accent),
                              ("light_background", "#fafafa"), ("light_accent", "#007A6C")):
        window.set_custom_color(color_name, color)
    return window.add_custom_scheme()


def test_custom_tab_offers_free_rgb_colors(window):
    assert window.tab_schemes.tabText(1) == "Benutzerdefiniert"
    assert window.btn_dark_accent.text() == "#FF9F0A"
    window.set_custom_color("light_background", "#fafafa")
    assert window.btn_light_background.text() == "#FAFAFA"


def test_custom_scheme_is_added_ticked_and_delivered(window):
    assert add_custom(window) is True

    box = window.scheme_boxes["eigen_1"]
    assert box.isChecked() and box.isVisible()
    fill(window, schemes=("blau",))
    assert window.chosen_schemes() == ("eigen_1", "blau")
    delivered = window.delivery()
    assert delivered.custom[0].dark_accent == "#00C2A8"
    assert [scheme.key for scheme in delivered.color_schemes()] == ["eigen_1", "blau"]


def test_custom_scheme_counts_toward_the_limit(window):
    for key in ("orange", "blau", "rot", "gruen"):
        window.scheme_boxes[key].setChecked(True)

    assert add_custom(window) is True
    assert window.scheme_boxes["eigen_1"].isChecked() is False
    assert window.scheme_boxes["eigen_1"].isEnabled() is False


@pytest.mark.parametrize(
    ("name", "dark_accent", "message"),
    [
        ("Blau", "#00C2A8", "gibt es schon"),
        ("Dunkel", "#151F28", "Kontrast"),
        ("", "#00C2A8", "Name"),
    ],
)
def test_bad_custom_schemes_are_refused(window, name, dark_accent, message):
    assert add_custom(window, name, dark_accent) is False
    assert message in window.lbl_status.text()
    assert "eigen_1" not in window.scheme_boxes
