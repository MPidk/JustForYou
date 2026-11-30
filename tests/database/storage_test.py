import json
import sqlite3
from decimal import Decimal

import pytest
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
from grundrechner.mod_calcbase import ResultItem

PASSWORD = "geheim"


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


def test_data_dir_should_create_folder_named_in_environment(data_folder):
    assert not data_folder.exists()
    assert data_dir() == data_folder
    assert data_folder.is_dir()


def test_data_dir_should_default_to_appdata(tmp_path, monkeypatch):
    monkeypatch.delenv(storage.DATA_DIR_ENV, raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert data_dir() == tmp_path / "JustForYou"
    assert (tmp_path / "JustForYou").is_dir()


def test_data_dir_should_fall_back_to_home_folder(tmp_path, monkeypatch):
    monkeypatch.delenv(storage.DATA_DIR_ENV, raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert data_dir() == tmp_path / ".justforyou"


def test_database_and_settings_path_should_lie_in_data_folder(data_folder):
    assert database_path() == data_folder / DATABASE_FILE == data_folder / "ergebnisliste.db"
    assert settings_path() == data_folder / SETTINGS_FILE == data_folder / "einstellungen.ini"


def test_database_exists_should_be_true_after_create(data_folder):
    assert not database_exists()
    make_database(database_path())
    assert database_exists()


def test_create_database_should_build_schema(tmp_path):
    connection = create_database(tmp_path / "neu.db", PASSWORD)
    try:
        assert {"REF_BRANCHES", "CALCULATIONS"} <= table_names(connection)
    finally:
        connection.close()


def test_open_database_should_read_saved_list_with_correct_password(tmp_path):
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


def test_open_database_should_return_none_for_wrong_password(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    assert open_database(path, "falsch") is None
    assert open_database(path, "") is None


def test_create_database_should_encrypt_file(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    make_database(path)
    assert not path.read_bytes().startswith(b"SQLite format 3")
    plain = sqlite3.connect(path)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            plain.execute("SELECT * FROM CALCULATIONS;").fetchall()
    finally:
        plain.close()


def test_open_database_should_return_none_without_creating_missing_file(tmp_path):
    path = tmp_path / "fehlt.db"
    assert open_database(path, PASSWORD) is None
    assert not path.exists()


@pytest.mark.parametrize(
    "password", ["a'b", "x'; DROP TABLE CALCULATIONS; --", "\"'\\'", "äöü ß"]
)
def test_open_database_should_accept_special_characters_in_password(tmp_path, password):
    path = tmp_path / "ergebnisliste.db"
    make_database(path, password)
    assert open_database(path, password[:-1]) is None
    connection = open_database(path, password)
    assert connection is not None
    try:
        assert "CALCULATIONS" in table_names(connection)
    finally:
        connection.close()


def test_create_database_throws_value_error_when_password_contains_null(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    with pytest.raises(ValueError):
        create_database(path, "ab\x00cd")
    assert not path.exists()
    make_database(path)
    assert open_database(path, PASSWORD + "\x00") is None


def test_create_database_throws_file_exists_error_when_file_exists(tmp_path):
    path = tmp_path / "ergebnisliste.db"
    path.write_bytes(b"Nutzerdaten")
    with pytest.raises(FileExistsError):
        create_database(path, PASSWORD)
    assert path.read_bytes() == b"Nutzerdaten"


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


def test_create_database_should_add_optional_items_and_inputs_columns(tmp_path):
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


def test_open_database_should_migrate_old_encrypted_database(tmp_path):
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


def test_migrate_should_create_missing_tables_and_be_repeatable():
    connection = sqlite3.connect(":memory:")
    try:
        migrate(connection)
        migrate(connection)
        assert {"REF_BRANCHES", "CALCULATIONS"} <= table_names(connection)
        assert column_names(connection).count("ITEMS") == 1
        assert column_names(connection).count("INPUTS") == 1
    finally:
        connection.close()


def test_migrate_should_add_items_column_to_old_schema():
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


def test_migrate_should_add_inputs_column_when_items_exist():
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


def test_inputs_to_json_should_be_read_back_exactly():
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


def test_inputs_to_json_should_keep_large_codes_exact():
    code = Decimal("12345678901234567890123456")
    inputs = CalculationInputs("mod_finance", "aktie", None, (code,))
    restored = inputs_from_json(inputs_to_json(inputs))
    assert restored is not None
    assert restored.values == (code,)


def test_inputs_to_json_should_return_none_for_infinite_value():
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
def test_inputs_from_json_should_return_none_for_unreadable_text(text):
    assert inputs_from_json(text) is None


def test_open_database_throws_error_of_failed_migration(tmp_path, monkeypatch):
    path = tmp_path / "ergebnisliste.db"
    make_old_database(path)

    def fail(_connection):
        raise sqlcipher.OperationalError("attempt to write a readonly database")

    monkeypatch.setattr(storage, "migrate", fail)
    with pytest.raises(sqlcipher.OperationalError):
        open_database(path, PASSWORD)
    assert path.exists()


def test_items_to_json_should_be_read_back_by_items_from_json():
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


def test_items_to_json_should_store_non_finite_values_as_null():
    text = items_to_json(
        [ResultItem("a", "x", Decimal("NaN")), ResultItem("b", "y", Decimal("Infinity"))]
    )
    assert json.loads(text) == [["a", "x", None], ["b", "y", None]]


def test_items_to_json_should_store_exact_decimal_text():
    text = items_to_json([ResultItem("Rate", "1054,99 €", Decimal("1054.99"))])
    assert json.loads(text) == [["Rate", "1054,99 €", "1054.99"]]
    assert items_from_json(text)[0].value == Decimal("1054.99")


@pytest.mark.parametrize(
    "text",
    [None, "", "kaputt", "{}", '"Text"', "42", "[1, 2]", '[["a"]]', "[" * 100_000, "\x00"],
)
def test_items_from_json_should_tolerate_broken_values(text):
    assert items_from_json(text) == ()


def test_items_from_json_should_skip_invalid_entries():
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


def test_create_database_should_remove_file_when_schema_fails(tmp_path, monkeypatch):
    def kaputt(_connection):
        raise RuntimeError("Schema kaputt")

    monkeypatch.setattr(storage, "migrate", kaputt)
    path = tmp_path / "ergebnisliste.db"
    with pytest.raises(RuntimeError, match="Schema kaputt"):
        create_database(path, PASSWORD)
    assert not path.exists()


def test_open_database_should_return_none_when_file_holds_no_result_list(tmp_path):
    path = tmp_path / "fremd.db"
    connection = sqlcipher.connect(str(path))
    connection.execute(storage.key_pragma(PASSWORD))
    connection.execute("CREATE TABLE ANDERES (WERT);")
    connection.commit()
    connection.close()
    assert open_database(path, PASSWORD) is None
