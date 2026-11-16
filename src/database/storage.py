"""
Ablage der Ergebnisliste und der Einstellungen im Benutzerprofil (Kap. 8).

Standardordner ist ``%APPDATA%\\JustForYou``. Mit der Umgebungsvariable
``JFY_DATA_DIR`` lässt sich ein anderer Ordner wählen (z. B. für Tests).
Die Ergebnisliste ist mit SQLCipher verschlüsselt (/F50/).
"""

import os
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlite

APP_NAME = "JustForYou"
DATA_DIR_ENV = "JFY_DATA_DIR"
FALLBACK_DIR = ".justforyou"
DATABASE_FILE = "ergebnisliste.db"
SETTINGS_FILE = "einstellungen.ini"

SCHEMA = """
CREATE TABLE IF NOT EXISTS REF_BRANCHES (ID INTEGER NOT NULL PRIMARY KEY, BRANCH TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS CALCULATIONS (
    ID INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    CALCULATION TEXT NOT NULL,
    CREATED_ON ANY DEFAULT (current_timestamp) NOT NULL,
    BRANCH_ID INTEGER NOT NULL,
    RESULT TEXT NOT NULL
);
"""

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
    return _password_pragma("key", password)


def rekey_pragma(password: str) -> str:
    return _password_pragma("rekey", password)


def create_database(path: Path, password: str) -> sqlite.Connection:
    """Legt eine neue verschlüsselte Datenbank mit leerem Schema an."""
    if path.exists():
        raise FileExistsError(str(path))
    pragma = key_pragma(password)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite.connect(str(path))
    try:
        connection.execute(pragma)
        connection.executescript(SCHEMA)
        connection.commit()
    except Exception:
        connection.close()
        path.unlink(missing_ok=True)
        raise
    return connection


def _open_with(path: Path, pragmas: tuple[str, ...]) -> sqlite.Connection | None:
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
    """Öffnet die Ergebnisliste; None bei falschem Passwort oder fehlender Datei."""
    if not path.is_file():
        return None
    try:
        pragma = key_pragma(password)
    except ValueError:
        return None
    for extra in PRAGMA_CANDIDATES:
        connection = _open_with(path, (pragma, *extra))
        if connection is not None:
            return connection
    return None


def change_password(connection: sqlite.Connection, password: str) -> None:
    """Verschlüsselt die geöffnete Datenbank mit einem neuen Passwort."""
    pragma = rekey_pragma(password)
    connection.commit()
    connection.execute(pragma)
    connection.execute(CHECK_QUERY).fetchone()
