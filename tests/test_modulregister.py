import sqlite3

import main

from modulregister import registry
from modulregister.registry import (
    MOD_CREDIT,
    MOD_FINANCE,
    MOD_GRADES,
    MOD_IT,
    OPTIONAL_MODULES,
    STATUS_ACTIVE,
    STATUS_BROKEN,
    STATUS_MISSING,
    ModuleSpec,
    check_module,
    import_all,
    load_modules,
    register_modules,
    registered_modules,
)

ALL_KEYS = {MOD_CREDIT, MOD_FINANCE, MOD_GRADES, MOD_IT}


def _passes(module):
    return True


def _fails(module):
    return False


def _crashes(module):
    raise ZeroDivisionError


def _must_not_run(spec):
    raise AssertionError("Module dürfen nach der Registrierung nicht erneut geprüft werden.")


MISSING = ModuleSpec("mod_gibt_es_nicht", "Fehlt", _passes)
BROKEN_IT = ModuleSpec(MOD_IT, "IT-Berechnung", _fails)
CREDIT = next(spec for spec in OPTIONAL_MODULES if spec.key == MOD_CREDIT)


def read_rows(path):
    connection = sqlite3.connect(path)
    try:
        return dict(connection.execute("SELECT MODULE, STATUS FROM MODULES;").fetchall())
    finally:
        connection.close()


def test_all_modules_pass_their_check():
    assert {spec.key: check_module(spec) for spec in OPTIONAL_MODULES} == dict.fromkeys(
        ALL_KEYS, STATUS_ACTIVE
    )


def test_missing_module_file():
    assert check_module(MISSING) == STATUS_MISSING


def test_failing_check_marks_module_broken():
    assert check_module(BROKEN_IT) == STATUS_BROKEN


def test_crashing_check_marks_module_broken():
    assert check_module(ModuleSpec(MOD_IT, "IT-Berechnung", _crashes)) == STATUS_BROKEN


def test_register_saves_every_status(tmp_path):
    path = tmp_path / "modules.db"
    register_modules(path, (CREDIT, BROKEN_IT, MISSING))
    assert read_rows(path) == {
        MOD_CREDIT: STATUS_ACTIVE,
        MOD_IT: STATUS_BROKEN,
        MISSING.key: STATUS_MISSING,
    }
    assert registered_modules(path) == {MOD_CREDIT}


def test_registering_again_replaces_old_result(tmp_path):
    path = tmp_path / "modules.db"
    register_modules(path, (BROKEN_IT,))
    register_modules(path)
    assert registered_modules(path) == ALL_KEYS


def test_load_registers_on_first_start_and_remembers(tmp_path, monkeypatch):
    path = tmp_path / "modules.db"
    assert set(load_modules(path)) == ALL_KEYS
    assert path.exists()

    monkeypatch.setattr(registry, "check_module", _must_not_run)
    assert set(load_modules(path)) == ALL_KEYS


def test_load_enables_only_registered_modules(tmp_path):
    path = tmp_path / "modules.db"
    register_modules(path, (CREDIT, BROKEN_IT))
    assert set(load_modules(path)) == {MOD_CREDIT}


def test_damaged_registry_falls_back_to_check(tmp_path):
    path = tmp_path / "modules.db"
    path.write_bytes(b"keine Datenbank")
    assert set(load_modules(path)) == ALL_KEYS


def test_register_command_reports_broken_module(monkeypatch, capsys):
    monkeypatch.setattr(main, "register_modules", lambda: {MOD_IT: STATUS_BROKEN})
    assert main.register() == 1
    assert "mod_it: fehlerhaft" in capsys.readouterr().out


def test_register_command_succeeds_without_broken_module(monkeypatch):
    monkeypatch.setattr(
        main, "register_modules", lambda: {MOD_CREDIT: STATUS_ACTIVE, MOD_IT: STATUS_MISSING}
    )
    assert main.register() == 0


def test_without_modules_only_basic_tabs_remain(make_window):
    window = make_window({})
    for tab in (window.tab_credit, window.tab_finance, window.tab_grades, window.tab_it):
        assert window.tabw_modules.indexOf(tab) == -1
    assert window.tabw_modules.indexOf(window.tab_math) != -1
    assert window.tabw_modules.indexOf(window.tab_pct) != -1
    assert not window.act_new_finance.isVisible()
    assert not window.act_new_grades.isVisible()
    assert not window.act_new_it.isVisible()
    assert not window.menu_new_credit.menuAction().isVisible()
    assert not any(action.isEnabled() for action in window.menu_new_credit.actions())


def test_registered_module_stays_visible(make_window):
    window = make_window({MOD_CREDIT: import_all()[MOD_CREDIT]})
    assert window.tabw_modules.indexOf(window.tab_credit) != -1
    assert window.menu_new_credit.menuAction().isVisible()
    assert window.tabw_modules.indexOf(window.tab_finance) == -1
    assert window.cmb_fx_source_currency.count() == 0
