r"""
Ablage der Ergebnisliste und der Einstellungen im Benutzerprofil (Kap. 8).

Standardordner ist ``%APPDATA%\\JustForYou``. Mit der Umgebungsvariable
``JFY_DATA_DIR`` lässt sich ein anderer Ordner wählen (z. B. für Tests).
Die Ergebnisliste ist mit SQLCipher verschlüsselt (/F50/).

Die Spalte ``CALCULATIONS.ITEMS`` enthält die Einzelwerte eines Ergebnisses
als JSON-Liste aus ``[Bezeichnung, Text, Wert]`` (siehe ``items_to_json``);
sie ist optional, ältere Einträge haben dort NULL.

Die Spalte ``CALCULATIONS.INPUTS`` enthält bei Rechnungen eines Branchenmoduls,
womit gerechnet wurde (Modul, Funktion, Modus, Eingabewerte; siehe
``inputs_to_json``), damit sich die ganze Rechnung später wieder bearbeiten
lässt. Auch sie ist optional (Grundrechner und ältere Einträge: NULL).

Die Spalte ``CALCULATIONS.BRANCH_ID`` verweist per Fremdschlüssel auf
``REF_BRANCHES.ID``; SQLite prüft ihn, weil ``migrate`` ``PRAGMA foreign_keys``
einschaltet. Ältere Datenbanken ohne Fremdschlüssel baut ``migrate`` einmalig
um (IDs und Einträge bleiben erhalten). Einträge, deren Bereich in
``REF_BRANCHES`` fehlt, bekommen dabei den Bereich „Unbekannt“.
"""

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlite

from grundrechner.mod_calcbase import ResultItem, is_representable, to_decimal

APP_NAME = "JustForYou"
DATA_DIR_ENV = "JFY_DATA_DIR"
FALLBACK_DIR = ".justforyou"
DATABASE_FILE = "ergebnisliste.db"
SETTINGS_FILE = "einstellungen.ini"
UNKNOWN_BRANCH = "Unbekannt"

CALCULATIONS_COLUMNS = """
    ID INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    CALCULATION TEXT NOT NULL,
    CREATED_ON ANY DEFAULT (current_timestamp) NOT NULL,
    BRANCH_ID INTEGER NOT NULL REFERENCES REF_BRANCHES (ID),
    RESULT TEXT NOT NULL,
    ITEMS TEXT,
    INPUTS TEXT
"""

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS REF_BRANCHES (ID INTEGER NOT NULL PRIMARY KEY, BRANCH TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS CALCULATIONS ({CALCULATIONS_COLUMNS});
"""

BRANCH_REFERENCE_MIGRATION = f"""
BEGIN;
INSERT INTO REF_BRANCHES (ID, BRANCH)
    SELECT DISTINCT BRANCH_ID, '{UNKNOWN_BRANCH}' FROM CALCULATIONS
    WHERE BRANCH_ID NOT IN (SELECT ID FROM REF_BRANCHES);
CREATE TABLE CALCULATIONS_NEW ({CALCULATIONS_COLUMNS});
INSERT INTO CALCULATIONS_NEW (ID, CALCULATION, CREATED_ON, BRANCH_ID, RESULT, ITEMS, INPUTS)
    SELECT ID, CALCULATION, CREATED_ON, BRANCH_ID, RESULT, ITEMS, INPUTS FROM CALCULATIONS;
DROP TABLE CALCULATIONS;
ALTER TABLE CALCULATIONS_NEW RENAME TO CALCULATIONS;
COMMIT;
"""

ADDED_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("CALCULATIONS", "ITEMS", "TEXT"),
    ("CALCULATIONS", "INPUTS", "TEXT"),
)

PRAGMA_CANDIDATES: tuple[tuple[str, ...], ...] = (
    (),
    ("PRAGMA cipher_compatibility = 3;",),
    (
        "PRAGMA cipher_page_size = 1024;",
        "PRAGMA kdf_iter = 64000;",
        "PRAGMA cipher_hmac_algorithm = HMAC_SHA1;",
        "PRAGMA cipher_kdf_algorithm = PBKDF2_HMAC_SHA1;",
    ),
)

CHECK_QUERY = "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'CALCULATIONS';"


def data_dir() -> Path:
    """Ordner für Ergebnis- und Einstellungsdateien; wird bei Bedarf angelegt."""
    override = os.environ.get(DATA_DIR_ENV)
    appdata = os.environ.get("APPDATA")
    if override:
        path = Path(override)
    elif appdata:
        path = Path(appdata) / APP_NAME
    else:
        path = Path.home() / FALLBACK_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    """Verschlüsselte Ergebnisliste."""
    return data_dir() / DATABASE_FILE


def settings_path() -> Path:
    """Einstellungsdatei für ``QSettings(..., QSettings.Format.IniFormat)``."""
    return data_dir() / SETTINGS_FILE


def database_exists(path: Path | None = None) -> bool:
    """True, wenn die Ergebnisliste (Datenbankdatei) schon angelegt ist."""
    return (path or database_path()).is_file()


def _password_pragma(name: str, password: str) -> str:
    """
    PRAGMA mit dem Passwort als SQL-Zeichenkette.

    PRAGMA-Anweisungen kennen keine gebundenen Parameter. Innerhalb einer
    Zeichenkette in einfachen Anführungszeichen ist nur das Anführungszeichen
    selbst ein Sonderzeichen; es wird verdoppelt. Nullzeichen würden die
    Anweisung abschneiden und sind deshalb verboten.
    """
    if "\x00" in password:
        raise ValueError("Das Passwort enthält ein ungültiges Zeichen.")
    quoted = password.replace("'", "''")
    return f"PRAGMA {name} = '{quoted}';"


def key_pragma(password: str) -> str:
    """PRAGMA, das die Datenbank mit ``password`` öffnet."""
    return _password_pragma("key", password)


def _columns(connection: sqlite.Connection, table: str) -> set[str]:
    """Spaltennamen einer Tabelle in Großbuchstaben."""
    rows = connection.execute(f"PRAGMA table_info({table});").fetchall()
    return {str(row[1]).upper() for row in rows}


def _references_branches(connection: sqlite.Connection) -> bool:
    """True, wenn ``CALCULATIONS.BRANCH_ID`` schon als Fremdschlüssel auf REF_BRANCHES zeigt."""
    rows = connection.execute("PRAGMA foreign_key_list(CALCULATIONS);").fetchall()
    return any(str(row[2]).upper() == "REF_BRANCHES" for row in rows)


def migrate(connection: sqlite.Connection) -> None:
    """
    Bringt eine geöffnete Ergebnisliste auf das aktuelle Schema.

    Fehlende Tabellen werden angelegt, Spalten aus ``ADDED_COLUMNS``, die eine
    ältere Datenbank noch nicht hat, per ``ALTER TABLE … ADD COLUMN`` ergänzt.
    Fehlt der Fremdschlüssel auf REF_BRANCHES, wird CALCULATIONS in einer
    Transaktion neu aufgebaut (SQLite kann Fremdschlüssel nicht nachträglich
    hinzufügen). Danach prüft SQLite den Fremdschlüssel bei jedem Eintrag.
    Vorhandene Einträge bleiben erhalten; ein erneuter Aufruf ändert nichts.
    """
    connection.executescript(SCHEMA)
    for table, column, kind in ADDED_COLUMNS:
        if column not in _columns(connection, table):
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind};")
    connection.commit()
    if not _references_branches(connection):
        connection.executescript(BRANCH_REFERENCE_MIGRATION)
    connection.execute("PRAGMA foreign_keys = ON;")


def _json_value(value: Decimal | None) -> str | None:
    """Zahlenwert exakt als Text (z. B. "1054.99"), damit nichts gerundet wird (/M110/)."""
    if value is None or not is_representable(value):
        return None
    return format(value.normalize(), "f")


def items_to_json(items: Iterable[ResultItem]) -> str:
    """Einzelwerte als JSON-Liste aus ``[Bezeichnung, Text, Wert]`` für die Spalte ITEMS."""
    rows = [[item.label, item.text, _json_value(item.value)] for item in items]
    return json.dumps(rows, ensure_ascii=False, allow_nan=False)


def _stored_number(value: str | int | float | None) -> Decimal | None:
    """Wert aus ITEMS: Text (neu) oder Zahl (ältere Einträge); unlesbar oder unendlich: None."""
    if value is None:
        return None
    try:
        number = Decimal(value) if isinstance(value, str) else to_decimal(value)
    except ArithmeticError:
        return None
    return number if is_representable(number) else None


def _item_from_row(row: object) -> ResultItem | None:
    """Gespeicherte Ergebniszeile einlesen; None bei ungültigem Format."""
    if not isinstance(row, list) or len(row) != 3:
        return None
    label, text, value = row
    if not isinstance(label, str) or not isinstance(text, str):
        return None
    if isinstance(value, bool) or not isinstance(value, str | int | float | None):
        return None
    return ResultItem(label, text, _stored_number(value))


def items_from_json(text: str | None) -> tuple[ResultItem, ...]:
    """
    Einzelwerte aus der Spalte ITEMS.

    Bei None, leerem oder unlesbarem Text ist das Ergebnis leer; einzelne
    ungültige Einträge werden übersprungen, ein Wert, der keine endliche Zahl
    ist, wird zu None.
    """
    if not text:
        return ()
    try:
        rows = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return ()
    if not isinstance(rows, list):
        return ()
    return tuple(item for item in map(_item_from_row, rows) if item is not None)


@dataclass(frozen=True)
class CalculationInputs:
    """
    Womit eine Funktion eines Branchenmoduls gerechnet hat (Spalte INPUTS).

    ``module`` ist der Modulschlüssel (z. B. „mod_percent“), ``function`` der
    Schlüssel der Funktion, ``mode`` ihr Modus (None bei Modulen ohne Modi) und
    ``values`` die Eingabewerte in der Reihenfolge der Abfrage.
    """

    module: str
    function: str
    mode: str | None
    values: tuple[Decimal, ...]


def inputs_to_json(inputs: CalculationInputs) -> str | None:
    """
    Eingaben als JSON-Objekt für die Spalte INPUTS, Werte exakt als Text.

    None, wenn ein Wert keine endliche Zahl ist (dann lässt sich nicht exakt speichern).
    """
    values = [_json_value(value) for value in inputs.values]
    if any(value is None for value in values):
        return None
    data = {
        "module": inputs.module,
        "function": inputs.function,
        "mode": inputs.mode,
        "values": values,
    }
    return json.dumps(data, ensure_ascii=False, allow_nan=False)


def inputs_from_json(text: str | None) -> CalculationInputs | None:
    """json.loads, Schlüssel und Typen prüfen, Werte über _stored_number; sonst None."""
    if not text:
        return None
    try:
        data = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    keys = ("module", "function", "mode", "values")
    module, function, mode, raw = (data.get(key) for key in keys)
    if not isinstance(module, str) or not isinstance(function, str):
        return None
    if mode is not None and not isinstance(mode, str):
        return None
    if not isinstance(raw, list) or not all(isinstance(value, str) for value in raw):
        return None
    values = [_stored_number(value) for value in raw]
    if any(value is None for value in values):
        return None
    return CalculationInputs(module, function, mode, tuple(v for v in values if v is not None))


def create_database(path: Path, password: str) -> sqlite.Connection:
    """Legt eine neue verschlüsselte Datenbank mit leerem Schema an."""
    if path.exists():
        raise FileExistsError(str(path))
    pragma = key_pragma(password)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite.connect(str(path))
    try:
        connection.execute(pragma)
        migrate(connection)
    except Exception:
        connection.close()
        path.unlink(missing_ok=True)
        raise
    return connection


def _open_with(path: Path, pragmas: tuple[str, ...]) -> sqlite.Connection | None:
    """Datenbank mit den PRAGMAs öffnen; None, wenn sie so nicht lesbar ist."""
    connection = sqlite.connect(str(path))
    try:
        for pragma in pragmas:
            connection.execute(pragma)
        found = connection.execute(CHECK_QUERY).fetchone()
    except sqlite.DatabaseError:
        connection.close()
        return None
    if found is None:
        connection.close()
        return None
    return connection


def open_database(path: Path, password: str) -> sqlite.Connection | None:
    """
    PRAGMA key aus dem Passwort, PRAGMA_CANDIDATES nacheinander probieren, dann migrate; sonst None.

    None bei falschem Passwort oder fehlender Datei. Scheitert die Anpassung
    (z. B. schreibgeschützte Datei), wird der Fehler weitergereicht, damit er
    nicht als falsches Passwort zählt.
    """
    if not path.is_file():
        return None
    try:
        pragma = key_pragma(password)
    except ValueError:
        return None
    for extra in PRAGMA_CANDIDATES:
        connection = _open_with(path, (pragma, *extra))
        if connection is not None:
            try:
                migrate(connection)
            except Exception:
                connection.close()
                raise
            return connection
    return None
