import json
import os
import sqlite3
from decimal import Decimal

import main
import pytest
from config import MAX_DECRYPT_TRYS, MIN_PASSWORD_LENGTH
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit
from sqlcipher3 import dbapi2 as sqlcipher

from database import storage
from database.storage import (
    DATABASE_FILE,
    SETTINGS_FILE,
    CalculationInputs,
    create_database,
    data_dir,
    database_exists,
    database_path,
    inputs_from_json,
    inputs_to_json,
    items_from_json,
    items_to_json,
    migrate,
    open_database,
    settings_path,
)
from db_encryption.history_lock import (
    SETTING_TRIES,
    HistoryLock,
    format_wait,
    password_problem,
    wait_seconds,
    wait_text,
)
from grundrechner.mod_calcbase import ResultItem

PASSWORD = "geheim"


@pytest.fixture(scope="module")
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def data_folder(tmp_path, monkeypatch):
    folder = tmp_path / "daten"
    monkeypatch.setenv(storage.DATA_DIR_ENV, str(folder))
    return folder


def table_names(connection):
    rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table';").fetchall()
    return {row[0] for row in rows}


def make_database(path, password=PASSWORD):
    connection = create_database(path, password)
    connection.execute("INSERT INTO REF_BRANCHES (ID, BRANCH) VALUES (1, 'Grundrechner');")
    connection.execute(
        "INSERT INTO CALCULATIONS (CALCULATION, BRANCH_ID, RESULT) VALUES ('1+1', 1, '2');"
    )
    connection.commit()
    connection.close()


def test_data_dir_from_environment_is_created(data_folder):
    assert not data_folder.exists()
    assert data_dir() == data_folder
    assert data_folder.is_dir()


def test_data_dir_defaults_to_appdata(tmp_path, monkeypatch):
    monkeypatch.delenv(storage.DATA_DIR_ENV, raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert data_dir() == tmp_path / "JustForYou"
    assert (tmp_path / "JustForYou").is_dir()


def test_data_dir_falls_back_to_home(tmp_path, monkeypatch):
    monkeypatch.delenv(storage.DATA_DIR_ENV, raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert data_dir() == tmp_path / ".justforyou"


def test_file_names_in_data_dir(data_folder):
    assert database_path() == data_folder / DATABASE_FILE == data_folder / "ergebnisliste.db"
    assert settings_path() == data_folder / SETTINGS_FILE == data_folder / "einstellungen.ini"


def test_database_exists_after_create(data_folder):
    assert not database_exists()
    make_database(database_path())
    assert database_exists()


def test_create_builds_schema(tmp_path):
    connection = create_database(tmp_path / "neu.db", PASSWORD)
    try:
        assert {"REF_BRANCHES", "CALCULATIONS"} <= table_names(connection)
    finally:
        connection.close()


def test_open_with_correct_password_reads_data(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    connection = open_database(path, PASSWORD)
    assert connection is not None
    try:
        assert {"REF_BRANCHES", "CALCULATIONS"} <= table_names(connection)
        assert connection.execute("SELECT CALCULATION, RESULT FROM CALCULATIONS;").fetchall() == [
            ("1+1", "2")
        ]
    finally:
        connection.close()


def test_wrong_password_returns_none(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    assert open_database(path, "falsch") is None
    assert open_database(path, "") is None


def test_file_is_encrypted(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    assert not path.read_bytes().startswith(b"SQLite format 3")
    plain = sqlite3.connect(path)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            plain.execute("SELECT * FROM CALCULATIONS;").fetchall()
    finally:
        plain.close()


def test_open_missing_file_creates_nothing(tmp_path):
    path = tmp_path / "fehlt.db"
    assert open_database(path, PASSWORD) is None
    assert not path.exists()


@pytest.mark.parametrize(
    "password", ["a'b", "x'; DROP TABLE CALCULATIONS; --", "\"'\\'", "äöü ß"]
)
def test_special_characters_in_password(tmp_path, password):
    path = tmp_path / "ergebnisliste.db"
    make_database(path, password)
    assert open_database(path, password[:-1]) is None
    connection = open_database(path, password)
    assert connection is not None
    try:
        assert "CALCULATIONS" in table_names(connection)
    finally:
        connection.close()


def test_null_character_is_rejected(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    with pytest.raises(ValueError):
        create_database(path, "ab\x00cd")
    assert not path.exists()
    make_database(path)
    assert open_database(path, PASSWORD + "\x00") is None


def test_create_refuses_existing_file(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    path.write_bytes(b"Nutzerdaten")
    with pytest.raises(FileExistsError):
        create_database(path, PASSWORD)
    assert path.read_bytes() == b"Nutzerdaten"


@pytest.mark.parametrize(
    ("password", "confirmation", "expected"),
    [
        ("", "", "Bitte ein Passwort eingeben."),
        ("abc", "abc", f"mindestens {MIN_PASSWORD_LENGTH} Zeichen"),
        ("abcd", "abce", "stimmen nicht überein"),
        ("ab\x00d", "ab\x00d", "ungültiges Zeichen"),
    ],
)
def test_password_problem(password, confirmation, expected):
    problem = password_problem(password, confirmation)
    assert problem is not None
    assert expected in problem


def test_password_problem_accepts_valid_password():
    assert MIN_PASSWORD_LENGTH == 4
    assert password_problem("abcd", "abcd") is None


@pytest.fixture
def make_lock(qt_app):
    created = []

    def make(path):
        lock = HistoryLock(path)
        lock.opened = []
        lock.unlocked.connect(lock.opened.append)
        created.append(lock)
        return lock

    yield make
    for lock in created:
        for connection in lock.opened:
            connection.close()
        lock.deleteLater()


def fill(lock, password, confirmation=""):
    lock.le_password.setText(password)
    lock.le_password_confirm.setText(confirmation)


def test_lock_sets_up_a_new_password_on_first_start(make_lock, tmp_path):
    path = tmp_path / "ergebnisliste.db"
    lock = make_lock(path)
    assert lock.setup_mode()
    assert lock.lbl_lock_title.text() == "Ergebnisliste einrichten"
    assert "nicht ändern" in lock.lbl_lock_hint.text()
    assert not lock.le_password_confirm.isHidden()
    assert lock.btn_unlock.text() == "Passwort festlegen"

    fill(lock, "abc", "abc")
    assert not lock.submit()
    assert "mindestens 4 Zeichen" in lock.lbl_lock_error.text()
    assert not path.exists()

    fill(lock, "abcd", "abce")
    assert not lock.submit()
    assert "stimmen nicht überein" in lock.lbl_lock_error.text()
    assert lock.le_password_confirm.text() == ""
    assert not path.exists()

    fill(lock, "abcd", "abcd")
    assert lock.submit()
    assert len(lock.opened) == 1
    assert lock.le_password.text() == ""
    assert lock.lbl_lock_error.isHidden()
    reopened = open_database(path, "abcd")
    assert reopened is not None
    reopened.close()


def test_lock_reports_create_error(make_lock, tmp_path, monkeypatch):
    def broken(*_args):
        raise OSError("kein Schreibrecht")

    monkeypatch.setattr("db_encryption.history_lock.create_database", broken)
    lock = make_lock(tmp_path / "ergebnisliste.db")
    fill(lock, "abcd", "abcd")
    assert not lock.submit()
    assert lock.opened == []
    assert "kein Schreibrecht" in lock.lbl_lock_error.text()


def test_lock_show_password(make_lock, tmp_path):
    lock = make_lock(tmp_path / "ergebnisliste.db")
    lock.cb_show.setChecked(True)
    assert lock.le_password.echoMode() == QLineEdit.EchoMode.Normal
    assert lock.le_password_confirm.echoMode() == QLineEdit.EchoMode.Normal
    lock.cb_show.setChecked(False)
    assert lock.le_password.echoMode() == QLineEdit.EchoMode.Password
    assert lock.le_password_confirm.echoMode() == QLineEdit.EchoMode.Password


def test_lock_uses_data_dir(qt_app, data_folder):
    assert HistoryLock().db_path == data_folder / DATABASE_FILE


def test_lock_opens_database_with_enter(make_lock, tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    lock = make_lock(path)
    assert not lock.setup_mode()
    assert lock.lbl_lock_title.text() == "Ergebnisliste gesperrt"
    assert lock.le_password_confirm.isHidden()
    assert lock.btn_unlock.text() == "Entsperren"

    assert not lock.submit()
    assert "Bitte das Passwort eingeben" in lock.lbl_lock_error.text()
    lock.le_password.setText("falsch")
    assert not lock.submit()
    assert lock.lbl_lock_error.text() == "Passwort falsch."
    assert lock.tries == 1

    lock.le_password.setText(PASSWORD)
    QTest.keyClick(lock.le_password, QtCore.Qt.Key.Key_Return)
    assert len(lock.opened) == 1
    assert lock.tries == 0
    rows = lock.opened[0].execute("SELECT CALCULATION FROM CALCULATIONS;").fetchall()
    assert rows == [("1+1",)]


@pytest.mark.parametrize(
    ("tries", "seconds"), [(0, 0), (1, 0), (2, 0), (3, 30), (4, 60), (5, 300), (9, 300)]
)
def test_wait_seconds_grow_from_the_third_wrong_password(tries, seconds):
    assert MAX_DECRYPT_TRYS == 3
    assert wait_seconds(tries) == seconds


@pytest.mark.parametrize(
    ("seconds", "countdown", "words"),
    [(30, "0:30", "30 Sekunden"), (60, "1:00", "1 Minute"), (300, "5:00", "5 Minuten")],
)
def test_wait_formats(seconds, countdown, words):
    assert format_wait(seconds) == countdown
    assert wait_text(seconds) == words


@pytest.fixture
def clock(monkeypatch):
    current = [1_000_000.0]
    monkeypatch.setattr("db_encryption.history_lock.now", lambda: current[0])
    return current


def wrong_password(lock):
    lock.le_password.setText("falsch")
    return lock.submit()


def test_lock_waits_after_too_many_tries_and_keeps_the_database(make_lock, tmp_path, clock):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    lock = make_lock(path)
    assert not wrong_password(lock)
    assert lock.lbl_lock_error.text() == "Passwort falsch."
    assert not wrong_password(lock)
    assert "Wartezeit von 30 Sekunden" in lock.lbl_lock_error.text()
    assert lock.le_password.isEnabled()

    for seconds in (30, 60, 300, 300):
        assert not wrong_password(lock)
        assert path.exists()
        assert not lock.le_password.isEnabled()
        assert not lock.btn_unlock.isEnabled()
        assert lock.timer.isActive()
        assert format_wait(seconds) in lock.lbl_lock_error.text()

        lock.le_password.setText(PASSWORD)
        assert not lock.submit()
        assert lock.opened == []

        clock[0] += seconds - 1
        lock.tick()
        assert "0:01" in lock.lbl_lock_error.text()
        clock[0] += 1
        lock.tick()
        assert lock.le_password.isEnabled()
        assert lock.btn_unlock.isEnabled()
        assert not lock.timer.isActive()
        assert lock.lbl_lock_error.isHidden()

    lock.le_password.setText(PASSWORD)
    assert lock.submit()
    assert len(lock.opened) == 1
    assert lock.tries == 0
    assert lock.settings.value(SETTING_TRIES) is None


def test_lock_wait_survives_a_restart(make_lock, tmp_path, clock):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    first = make_lock(path)
    for _ in range(MAX_DECRYPT_TRYS):
        wrong_password(first)

    clock[0] += 10
    restarted = make_lock(path)
    assert restarted.tries == MAX_DECRYPT_TRYS
    assert restarted.remaining() == 20
    assert not restarted.le_password.isEnabled()
    assert "0:20" in restarted.lbl_lock_error.text()

    clock[0] += 20
    restarted.tick()
    restarted.le_password.setText(PASSWORD)
    assert restarted.submit()
    assert make_lock(path).tries == 0


def test_lock_ignores_unreadable_stored_state(make_lock, tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    settings = QtCore.QSettings(str(tmp_path / SETTINGS_FILE), QtCore.QSettings.Format.IniFormat)
    settings.setValue(SETTING_TRIES, "kaputt")
    settings.sync()
    lock = make_lock(path)
    assert lock.tries == 0
    assert lock.le_password.isEnabled()


def test_main_installs_german_qt_texts(qt_app):
    translator = main.install_german(qt_app)
    try:
        assert translator is not None
        box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        )
        assert box.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).text() == "Abbrechen"
        assert not hasattr(main, "password_dialog")
    finally:
        qt_app.removeTranslator(translator)


OLD_SCHEMA = """
CREATE TABLE REF_BRANCHES (ID INTEGER NOT NULL PRIMARY KEY, BRANCH TEXT NOT NULL);
CREATE TABLE CALCULATIONS (
    ID INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    CALCULATION TEXT NOT NULL,
    CREATED_ON ANY DEFAULT (current_timestamp) NOT NULL,
    BRANCH_ID INTEGER NOT NULL,
    RESULT TEXT NOT NULL
);
"""

SAMPLE_ITEMS = (
    ResultItem("Binär", "1010₂", Decimal(10)),
    ResultItem("Rate", "1054,99 €", Decimal("1054.99")),
    ResultItem("Note", "2-", None),
)


def column_names(connection, table="CALCULATIONS"):
    return [row[1] for row in connection.execute(f"PRAGMA table_info({table});").fetchall()]


def make_old_database(path, password=PASSWORD):
    connection = sqlcipher.connect(str(path))
    try:
        connection.execute(storage.key_pragma(password))
        connection.executescript(OLD_SCHEMA)
        connection.execute("INSERT INTO REF_BRANCHES (ID, BRANCH) VALUES (1, 'Grundrechner');")
        connection.execute(
            "INSERT INTO CALCULATIONS (CALCULATION, BRANCH_ID, RESULT) VALUES ('2*3', 1, '6');"
        )
        connection.commit()
    finally:
        connection.close()


def test_schema_has_optional_items_and_inputs_columns(tmp_path):
    connection = create_database(tmp_path / "neu.db", PASSWORD)
    try:
        assert column_names(connection)[-2:] == ["ITEMS", "INPUTS"]
        connection.execute(
            "INSERT INTO CALCULATIONS (CALCULATION, BRANCH_ID, RESULT) VALUES ('1+1', 1, '2');"
        )
        row = connection.execute("SELECT ITEMS, INPUTS FROM CALCULATIONS;").fetchone()
        assert row == (None, None)
    finally:
        connection.close()


def test_open_migrates_old_encrypted_database(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_old_database(path)
    assert open_database(path, "falsch") is None

    connection = open_database(path, PASSWORD)
    assert connection is not None
    try:
        assert column_names(connection)[-2:] == ["ITEMS", "INPUTS"]
        row = connection.execute("SELECT CALCULATION, RESULT, ITEMS FROM CALCULATIONS;").fetchone()
        assert row == ("2*3", "6", None)
        assert items_from_json(row[2]) == ()
        connection.execute(
            "INSERT INTO CALCULATIONS (CALCULATION, BRANCH_ID, RESULT, ITEMS) "
            "VALUES ('Zahlensysteme', 1, '1010₂', ?);",
            (items_to_json(SAMPLE_ITEMS),),
        )
        connection.commit()
    finally:
        connection.close()

    assert not path.read_bytes().startswith(b"SQLite format 3")
    reopened = open_database(path, PASSWORD)
    assert reopened is not None
    try:
        assert column_names(reopened).count("ITEMS") == 1
        assert column_names(reopened).count("INPUTS") == 1
        rows = reopened.execute("SELECT ITEMS FROM CALCULATIONS ORDER BY ID;").fetchall()
        assert [items_from_json(text) for (text,) in rows] == [(), SAMPLE_ITEMS]
    finally:
        reopened.close()


def test_migrate_is_idempotent_and_creates_missing_tables():
    connection = sqlite3.connect(":memory:")
    try:
        migrate(connection)
        migrate(connection)
        assert {"REF_BRANCHES", "CALCULATIONS"} <= table_names(connection)
        assert column_names(connection).count("ITEMS") == 1
        assert column_names(connection).count("INPUTS") == 1
    finally:
        connection.close()


def test_migrate_adds_column_to_old_plain_schema():
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(OLD_SCHEMA)
        assert "ITEMS" not in column_names(connection)
        migrate(connection)
        migrate(connection)
        assert column_names(connection).count("ITEMS") == 1
        assert column_names(connection).count("INPUTS") == 1
    finally:
        connection.close()


def test_migrate_adds_inputs_to_database_that_already_has_items():
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(OLD_SCHEMA)
        connection.execute("ALTER TABLE CALCULATIONS ADD COLUMN ITEMS TEXT;")
        connection.execute(
            "INSERT INTO CALCULATIONS (CALCULATION, BRANCH_ID, RESULT, ITEMS) "
            "VALUES ('Zahlensysteme', 1, '1010₂', ?);",
            (items_to_json(SAMPLE_ITEMS),),
        )
        migrate(connection)
        assert column_names(connection)[-2:] == ["ITEMS", "INPUTS"]
        row = connection.execute("SELECT ITEMS, INPUTS FROM CALCULATIONS;").fetchone()
        assert items_from_json(row[0]) == SAMPLE_ITEMS
        assert row[1] is None
    finally:
        connection.close()


SAMPLE_INPUTS = CalculationInputs(
    "mod_credit", "ratenkredit", None, (Decimal("12000"), Decimal("4.5"), Decimal("12"))
)


def test_inputs_round_trip_exactly():
    text = inputs_to_json(SAMPLE_INPUTS)
    assert text is not None
    assert json.loads(text) == {
        "module": "mod_credit",
        "function": "ratenkredit",
        "mode": None,
        "values": ["12000", "4.5", "12"],
    }
    assert inputs_from_json(text) == SAMPLE_INPUTS
    with_mode = CalculationInputs("mod_grades", "notenauswertung", "Punkte 0–15", (Decimal(15),))
    assert inputs_from_json(inputs_to_json(with_mode)) == with_mode


def test_inputs_keep_large_codes_exact():
    code = Decimal("12345678901234567890123456")
    inputs = CalculationInputs("mod_finance", "aktie", None, (code,))
    restored = inputs_from_json(inputs_to_json(inputs))
    assert restored is not None
    assert restored.values == (code,)


def test_inputs_with_infinite_value_are_not_stored():
    inputs = CalculationInputs("mod_percent", "prozent_dazu", None, (Decimal("Infinity"),))
    assert inputs_to_json(inputs) is None


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "kein json",
        "[]",
        '{"module": "mod_percent", "function": "prozent_dazu", "values": [1]}',
        '{"module": 1, "function": "prozent_dazu", "values": []}',
        '{"module": "mod_percent", "function": "prozent_dazu", "mode": 3, "values": []}',
        '{"module": "mod_percent", "function": "prozent_dazu", "values": ["NaN"]}',
        '{"module": "mod_percent", "function": "prozent_dazu", "values": ["abc"]}',
        '{"module": "mod_percent", "function": "prozent_dazu", "values": "1"}',
    ],
)
def test_unreadable_inputs_are_none(text):
    assert inputs_from_json(text) is None


def test_migration_error_is_not_reported_as_wrong_password(tmp_path, monkeypatch):
    path = tmp_path / "ergebnisliste.db"
    make_old_database(path)

    def fail(_connection):
        raise sqlcipher.OperationalError("attempt to write a readonly database")

    monkeypatch.setattr(storage, "migrate", fail)
    with pytest.raises(sqlcipher.OperationalError):
        open_database(path, PASSWORD)
    assert path.exists()


def test_items_json_round_trip():
    text = items_to_json(SAMPLE_ITEMS)
    assert json.loads(text) == [
        ["Binär", "1010₂", "10"],
        ["Rate", "1054,99 €", "1054.99"],
        ["Note", "2-", None],
    ]
    assert "₂" in text
    assert items_from_json(text) == SAMPLE_ITEMS
    assert items_to_json(()) == "[]"
    assert items_from_json("[]") == ()


def test_items_to_json_stores_non_finite_values_as_null():
    text = items_to_json(
        [ResultItem("a", "x", Decimal("NaN")), ResultItem("b", "y", Decimal("Infinity"))]
    )
    assert json.loads(text) == [["a", "x", None], ["b", "y", None]]


def test_items_to_json_stores_exact_decimal_text():
    text = items_to_json([ResultItem("Rate", "1054,99 €", Decimal("1054.99"))])
    assert json.loads(text) == [["Rate", "1054,99 €", "1054.99"]]
    assert items_from_json(text)[0].value == Decimal("1054.99")


@pytest.mark.parametrize(
    "text",
    [None, "", "kaputt", "{}", '"Text"', "42", "[1, 2]", '[["a"]]', "[" * 100_000, "\x00"],
)
def test_items_from_json_tolerates_broken_values(text):
    assert items_from_json(text) == ()


def test_items_from_json_skips_invalid_entries():
    text = (
        '[["Rate", "1,00 €", 1], ["nur zwei", "x"], [1, "x", 1], ["a", 2, 1], '
        '["Wahr", "x", true], ["Text", "x", "1.5"], ["Kaputt", "x", "abc"], '
        '["Liste", "x", [1]], ["Note", "2-", null], '
        '["NaN", "x", NaN], ["Unendlich", "x", 1e999], ["Riesig", "x", ' + "9" * 400 + "]]"
    )
    assert items_from_json(text) == (
        ResultItem("Rate", "1,00 €", Decimal(1)),
        ResultItem("Text", "x", Decimal("1.5")),
        ResultItem("Kaputt", "x", None),
        ResultItem("Note", "2-", None),
        ResultItem("NaN", "x", None),
        ResultItem("Unendlich", "x", None),
        ResultItem("Riesig", "x", None),
    )
    assert all(
        item.value is None or isinstance(item.value, Decimal) for item in items_from_json(text)
    )


def test_lock_open_error_is_no_wrong_password(make_lock, tmp_path, monkeypatch):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)

    def broken(*_args):
        raise sqlcipher.OperationalError("attempt to write a readonly database")

    monkeypatch.setattr("db_encryption.history_lock.open_database", broken)
    lock = make_lock(path)
    for _ in range(MAX_DECRYPT_TRYS + 1):
        lock.le_password.setText(PASSWORD)
        lock.submit()
    assert path.exists()
    assert lock.tries == 0
    assert "kein Passwortfehler" in lock.lbl_lock_error.text()
