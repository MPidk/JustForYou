import os
import sqlite3

import main
import pytest
from config import MAX_DECRYPT_TRYS, MIN_PASSWORD_LENGTH
from PyQt6 import QtWidgets
from PyQt6.QtWidgets import QApplication, QLineEdit

from database import storage
from database.storage import (
    DATABASE_FILE,
    SETTINGS_FILE,
    create_database,
    data_dir,
    database_exists,
    database_path,
    open_database,
    settings_path,
)
from db_encryption.change_password import ChangePassword
from db_encryption.decrypt_message import DecryptMessage
from db_encryption.setup_password import SetupPassword, password_problem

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


@pytest.fixture
def messages(monkeypatch):
    shown = []

    def record(kind):
        def show(_parent, _title, text, *_args):
            shown.append((kind, text))
            return QtWidgets.QMessageBox.StandardButton.Ok

        return show

    for kind in ("warning", "critical", "information"):
        monkeypatch.setattr(QtWidgets.QMessageBox, kind, record(kind))
    return shown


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


def test_change_password(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    connection = open_database(path, PASSWORD)
    storage.change_password(connection, "neues'passwort")
    connection.close()
    assert open_database(path, PASSWORD) is None
    reopened = open_database(path, "neues'passwort")
    assert reopened is not None
    reopened.close()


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


def fill(dialog, password, confirmation):
    dialog.le_password.setText(password)
    dialog.le_password_confirm.setText(confirmation)


def test_setup_dialog_rejects_short_password(qt_app, tmp_path, messages):
    dialog = SetupPassword(tmp_path / "ergebnisliste.db")
    fill(dialog, "abc", "abc")
    dialog.save_password()
    assert dialog.connection is None
    assert not (tmp_path / "ergebnisliste.db").exists()
    assert messages[0][0] == "warning"
    assert "mindestens 4 Zeichen" in messages[0][1]


def test_setup_dialog_rejects_different_passwords(qt_app, tmp_path, messages):
    dialog = SetupPassword(tmp_path / "ergebnisliste.db")
    fill(dialog, "abcd", "abce")
    dialog.save_password()
    assert dialog.connection is None
    assert dialog.le_password_confirm.text() == ""
    assert not (tmp_path / "ergebnisliste.db").exists()
    assert "stimmen nicht überein" in messages[0][1]


def test_setup_dialog_creates_database(qt_app, tmp_path, messages):
    path = tmp_path / "ergebnisliste.db"
    dialog = SetupPassword(path)
    fill(dialog, "abcd", "abcd")
    dialog.bb_setup.accepted.emit()
    assert messages == []
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    assert dialog.connection is not None
    dialog.connection.close()
    reopened = open_database(path, "abcd")
    assert reopened is not None
    reopened.close()


def test_setup_dialog_reports_error(qt_app, tmp_path, messages):
    path = tmp_path / "ergebnisliste.db"
    path.write_bytes(b"vorhanden")
    dialog = SetupPassword(path)
    fill(dialog, "abcd", "abcd")
    dialog.save_password()
    assert dialog.connection is None
    assert messages[0][0] == "critical"
    assert path.read_bytes() == b"vorhanden"


def test_setup_dialog_show_password(qt_app, tmp_path):
    dialog = SetupPassword(tmp_path / "ergebnisliste.db")
    dialog.cb_show.setChecked(True)
    assert dialog.le_password.echoMode() == QLineEdit.EchoMode.Normal
    assert dialog.le_password_confirm.echoMode() == QLineEdit.EchoMode.Normal
    dialog.cb_show.setChecked(False)
    assert dialog.le_password.echoMode() == QLineEdit.EchoMode.Password
    assert dialog.le_password_confirm.echoMode() == QLineEdit.EchoMode.Password


def test_setup_dialog_uses_data_dir(qt_app, data_folder):
    assert SetupPassword().db_path == data_folder / DATABASE_FILE


def test_decrypt_dialog_opens_database(qt_app, tmp_path, messages):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    dialog = DecryptMessage(path)
    dialog.le_password.setText(PASSWORD)
    dialog.try_decrypt()
    assert dialog.connection is not None
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Accepted
    dialog.connection.close()


def test_decrypt_dialog_deletes_database_after_too_many_tries(qt_app, tmp_path, messages):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    dialog = DecryptMessage(path)
    for attempt in range(1, MAX_DECRYPT_TRYS + 1):
        dialog.le_password.setText("falsch")
        dialog.try_decrypt()
        assert path.exists() == (attempt < MAX_DECRYPT_TRYS)
    assert dialog.connection is None
    assert dialog.result() == QtWidgets.QDialog.DialogCode.Rejected
    assert "gelöscht" in messages[-1][1]


def test_change_password_dialog(qt_app, tmp_path, messages):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    connection = open_database(path, PASSWORD)
    dialog = ChangePassword(connection)
    fill(dialog, "neu", "neu")
    dialog.change_password()
    assert "mindestens 4 Zeichen" in messages[-1][1]
    fill(dialog, "neues", "neues")
    dialog.change_password()
    assert messages[-1][0] == "information"
    connection.close()
    assert open_database(path, PASSWORD) is None
    reopened = open_database(path, "neues")
    assert reopened is not None
    reopened.close()


def test_first_start_asks_for_new_password(qt_app, data_folder):
    assert isinstance(main.password_dialog(), SetupPassword)
    assert not database_exists()


def test_later_start_asks_for_password(qt_app, data_folder):
    make_database(database_path())
    assert isinstance(main.password_dialog(), DecryptMessage)
