"""Lieferkonfiguration: Datei, Passwort-Hash, Schloss mit vorgegebenem Passwort, Programmstart."""

import json
import os

import main
import pytest
from config import MAX_DECRYPT_TRYS
from PyQt6.QtWidgets import QApplication

from auslieferung import delivery as delivery_module
from auslieferung.delivery import (
    ALGORITHM,
    DELIVERY_ENV,
    DELIVERY_FILE,
    Delivery,
    DeliveryError,
    delivery_path,
    hash_password,
    load_delivery,
    save_delivery,
)
from auslieferung.schemes import custom_scheme, key_colors
from database.storage import create_database
from db_encryption.history_lock import LOCKED_HINT, PRESET_HINT, HistoryLock

PASSWORD = "Kunde-2026"
FAST = 1_000
MODULES = ("mod_percent", "mod_credit")
SCHEMES = ("blau", "orange")


def fast_hash(password=PASSWORD):
    return hash_password(password, iterations=FAST)


def make_delivery(modules=MODULES, schemes=SCHEMES, password=PASSWORD):
    return Delivery(tuple(modules), tuple(schemes), fast_hash(password))


@pytest.fixture
def written(tmp_path):
    path = tmp_path / DELIVERY_FILE
    save_delivery(make_delivery(), path)
    return path


def test_hash_matches_only_its_password():
    stored = fast_hash()

    assert stored.matches(PASSWORD)
    assert not stored.matches("kunde-2026")
    assert not stored.matches("")
    assert PASSWORD not in stored.digest


def test_hash_uses_a_new_salt_each_time():
    first, second = fast_hash(), fast_hash()

    assert first.salt != second.salt
    assert first.digest != second.digest


def test_hash_with_fixed_salt_is_reproducible():
    salt = bytes(range(16))

    assert hash_password(PASSWORD, salt, FAST) == hash_password(PASSWORD, salt, FAST)


def test_default_iterations_are_strong():
    assert delivery_module.ITERATIONS >= 600_000


def test_delivery_survives_save_and_load(written):
    loaded = load_delivery(written)

    assert loaded.modules == MODULES
    assert loaded.schemes == SCHEMES
    assert loaded.password.matches(PASSWORD)


def test_delivery_file_holds_no_plain_password(written):
    text = written.read_text(encoding="utf-8")
    data = json.loads(text)

    assert PASSWORD not in text
    assert data["format"] == 1
    assert data["password"]["algorithm"] == ALGORITHM
    assert set(data) == {"format", "modules", "color_schemes", "password"}


@pytest.mark.parametrize(
    ("modules", "schemes", "message"),
    [
        ((), SCHEMES, "1 bis 3 Branchenmodule"),
        (("mod_a", "mod_b", "mod_c", "mod_d"), SCHEMES, "1 bis 3 Branchenmodule"),
        (("mod_percent", "mod_percent"), SCHEMES, "doppelt"),
        (("percent",), SCHEMES, "Ungültige Modulnamen"),
        (MODULES, (), "1 bis 4"),
        (MODULES, ("orange", "blau", "gruen", "rot", "pink"), "1 bis 4"),
        (MODULES, ("lila",), "Unbekannte Farbschemata"),
    ],
)
def test_invalid_selection_is_no_delivery(modules, schemes, message):
    with pytest.raises(DeliveryError, match=message):
        make_delivery(modules, schemes)


def change(path, **changes):
    data = json.loads(path.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if key.startswith("password_"):
            data["password"][key.removeprefix("password_")] = value
        else:
            data[key] = value
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"format": 2}, "Version"),
        ({"modules": "mod_percent"}, "Liste von Texten"),
        ({"color_schemes": [1, 2]}, "Liste von Texten"),
        ({"password": "Kunde-2026"}, "„password“"),
        ({"password_algorithm": "md5"}, "Passwortverfahren"),
        ({"password_iterations": 0}, "Iterationen"),
        ({"password_iterations": True}, "Iterationen"),
        ({"password_salt": "xyz"}, "Hex-Text"),
        ({"password_hash": ""}, "Hex-Text"),
    ],
)
def test_broken_delivery_file_is_reported(written, changes, message):
    change(written, **changes)

    with pytest.raises(DeliveryError, match=message):
        load_delivery(written)


@pytest.mark.parametrize("content", ["kein json", "[1, 2]", ""])
def test_unreadable_delivery_file_is_reported(tmp_path, content):
    path = tmp_path / DELIVERY_FILE
    path.write_text(content, encoding="utf-8")

    with pytest.raises(DeliveryError):
        load_delivery(path)


def test_no_delivery_when_started_from_source(monkeypatch):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)

    assert delivery_path() is None
    assert load_delivery() is None


def test_exe_without_delivery_file_behaves_as_before(tmp_path, monkeypatch):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)
    monkeypatch.setattr(delivery_module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(delivery_module.sys, "executable", str(tmp_path / "JustForYou.exe"))

    assert delivery_path() == tmp_path.resolve() / DELIVERY_FILE
    assert load_delivery() is None


def test_exe_reads_the_delivery_file_next_to_it(written, monkeypatch):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)
    monkeypatch.setattr(delivery_module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(delivery_module.sys, "executable", str(written.with_name("x.exe")))

    assert load_delivery().modules == MODULES


def test_environment_variable_simulates_a_delivery(written, monkeypatch):
    monkeypatch.setenv(DELIVERY_ENV, str(written))

    assert load_delivery().schemes == SCHEMES


def test_missing_file_named_in_the_environment_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv(DELIVERY_ENV, str(tmp_path / "fehlt.json"))

    with pytest.raises(DeliveryError, match="fehlt"):
        load_delivery()


@pytest.fixture(scope="module")
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_lock(qt_app):
    created = []

    def make(path, password=None):
        lock = HistoryLock(path, password=password)
        lock.opened = []
        lock.unlocked.connect(lock.opened.append)
        created.append(lock)
        return lock

    yield make
    for lock in created:
        for connection in lock.opened:
            connection.close()
        lock.deleteLater()


@pytest.fixture
def clock(monkeypatch):
    current = [1_000_000.0]
    monkeypatch.setattr("db_encryption.history_lock.now", lambda: current[0])
    return current


def enter(lock, password):
    lock.le_password.setText(password)
    return lock.submit()


def test_preset_password_needs_no_setup(make_lock, tmp_path):
    lock = make_lock(tmp_path / "liste.db", fast_hash())

    assert not lock.setup_mode()
    assert lock.lbl_lock_title.text() == "Ergebnisliste gesperrt"
    assert lock.lbl_lock_hint.text() == PRESET_HINT
    assert lock.le_password_confirm.isHidden()
    assert lock.btn_unlock.text() == "Entsperren"


def test_preset_password_creates_the_list_on_first_unlock(make_lock, tmp_path):
    path = tmp_path / "liste.db"
    lock = make_lock(path, fast_hash())

    assert enter(lock, PASSWORD)
    assert path.is_file()
    assert len(lock.opened) == 1


def test_wrong_preset_password_creates_nothing_and_counts(make_lock, tmp_path, clock):
    path = tmp_path / "liste.db"
    lock = make_lock(path, fast_hash())

    assert not enter(lock, "falsch")
    assert not path.exists()
    assert lock.tries == 1
    assert "Passwort falsch" in lock.lbl_lock_error.text()


def test_preset_password_waits_after_too_many_tries(make_lock, tmp_path, clock):
    lock = make_lock(tmp_path / "liste.db", fast_hash())
    for _ in range(MAX_DECRYPT_TRYS):
        enter(lock, "falsch")

    assert lock.remaining() > 0
    assert not enter(lock, PASSWORD)
    clock[0] += lock.remaining()
    assert enter(lock, PASSWORD)


def test_preset_password_opens_an_existing_list(make_lock, tmp_path):
    path = tmp_path / "liste.db"
    create_database(path, PASSWORD).close()
    lock = make_lock(path, fast_hash())

    assert lock.lbl_lock_hint.text() == LOCKED_HINT
    assert not enter(lock, "falsch")
    assert enter(lock, PASSWORD)


def test_end_user_cannot_choose_another_password(make_lock, tmp_path):
    path = tmp_path / "liste.db"
    lock = make_lock(path, fast_hash())
    lock.le_password_confirm.setText("MeinEigenes")

    assert not enter(lock, "MeinEigenes")
    assert not path.exists()


def test_list_with_another_password_counts_as_wrong(make_lock, tmp_path, clock):
    path = tmp_path / "liste.db"
    create_database(path, "anderes-passwort").close()
    lock = make_lock(path, fast_hash())

    assert not enter(lock, PASSWORD)
    assert lock.tries == 1


def test_mainwindow_hands_the_preset_password_to_the_lock(make_window):
    stored = fast_hash()
    window = make_window(locked=True, schemes=["blau"], password=stored)

    assert window.history_lock.preset_password is stored
    assert not window.history_lock.setup_mode()
    assert window.appearance.scheme == "blau"


def test_first_delivered_scheme_is_the_start_and_reset_scheme(make_window):
    window = make_window(schemes=["blau", "orange"])

    assert window.appearance.scheme == "blau"
    assert window.default_appearance().scheme == "blau"


def test_mainwindow_without_delivery_keeps_the_setup(make_window):
    window = make_window(locked=True)

    assert window.history_lock.preset_password is None


@pytest.fixture
def registered(monkeypatch):
    calls = []

    def fake_register(path=None, *, selection=None, specs=None):
        calls.append(selection)
        return dict.fromkeys(selection or ("mod_percent",), "aktiv")

    monkeypatch.setattr(main, "register_modules", fake_register)
    return calls


def test_register_uses_the_modules_of_the_delivery(written, monkeypatch, registered, capsys):
    monkeypatch.setenv(DELIVERY_ENV, str(written))

    assert main.register() == 0
    assert registered == [MODULES]


def test_register_without_delivery_keeps_the_old_selection(monkeypatch, registered):
    monkeypatch.delenv(DELIVERY_ENV, raising=False)

    assert main.register() == 0
    assert registered == [None]


def test_register_reports_a_broken_delivery(tmp_path, monkeypatch, registered, capsys):
    path = tmp_path / DELIVERY_FILE
    path.write_text("kaputt", encoding="utf-8")
    monkeypatch.setenv(DELIVERY_ENV, str(path))

    assert main.register() == 2
    assert "Ungültige Lieferkonfiguration" in capsys.readouterr().out
    assert registered == []


def own_scheme():
    return custom_scheme("eigen_1", "Firmenfarben", "#101820", "#00C2A8", "#FAFAFA", "#007A6C")


def test_custom_scheme_survives_the_delivery_file(tmp_path):
    path = tmp_path / DELIVERY_FILE
    delivery = Delivery(MODULES, ("eigen_1", "blau"), fast_hash(), (own_scheme(),))
    save_delivery(delivery, path)

    data = json.loads(path.read_text(encoding="utf-8"))
    loaded = load_delivery(path)

    assert data["custom_schemes"][0]["dark_accent"] == "#00C2A8"
    assert loaded.custom == (own_scheme(),)
    assert [scheme.key for scheme in loaded.color_schemes()] == ["eigen_1", "blau"]


def test_delivery_without_custom_schemes_keeps_the_old_format(written):
    assert "custom_schemes" not in json.loads(written.read_text(encoding="utf-8"))


def test_unknown_custom_key_is_no_delivery():
    with pytest.raises(DeliveryError, match="Unbekannte Farbschemata: eigen_2"):
        Delivery(MODULES, ("eigen_2",), fast_hash(), (own_scheme(),))


@pytest.mark.parametrize(
    ("custom", "message"),
    [
        ("kaputt", "Liste"),
        ([{"key": "eigen_1"}], "unvollständig"),
        ([{"key": "eigen_1", "title": "X", "dark_background": "#000000",
           "dark_accent": "#050505", "light_background": "#FFFFFF",
           "light_accent": "#000000"}], "Kontrast"),
    ],
)
def test_broken_custom_schemes_are_reported(written, custom, message):
    change(written, custom_schemes=custom)

    with pytest.raises(DeliveryError, match=message):
        load_delivery(written)


def test_mainwindow_uses_custom_schemes_from_the_delivery(make_window):
    window = make_window(schemes=[own_scheme(), "blau"])

    assert window.appearance.scheme == "eigen_1"
    assert key_colors("#00C2A8").top in window.styleSheet()
