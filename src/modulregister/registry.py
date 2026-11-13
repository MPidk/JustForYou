import contextlib
import importlib
import importlib.util
import sqlite3
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import ModuleType

PACKAGE = "branchenmodule"
REGISTRY_FILE = "modules.db"

MOD_CREDIT = "mod_credit"
MOD_FINANCE = "mod_finance"
MOD_GRADES = "mod_grades"
MOD_IT = "mod_it"

STATUS_ACTIVE = "aktiv"
STATUS_MISSING = "fehlt"
STATUS_BROKEN = "fehlerhaft"

SCHEMA = """
CREATE TABLE IF NOT EXISTS MODULES (
    MODULE TEXT NOT NULL PRIMARY KEY,
    TITLE TEXT NOT NULL,
    STATUS TEXT NOT NULL,
    CHECKED_ON TEXT NOT NULL
);
"""


def _check_credit(module: ModuleType) -> bool:
    result = module.CreditCalculator().calculate_single_repayment(1000, 12, 12)
    return bool(result.value == 1120)


def _check_finance(module: ModuleType) -> bool:
    result = module.FinanceCalculator().calculate("EUR", 100, "EUR")
    return "EUR" in module.CURRENCIES and result.value == 100


def _check_grades(module: ModuleType) -> bool:
    calculator = module.GradeCalculator()
    calculator.read_grades_from_string("10 11 12")
    return bool(calculator.get_count() == 3 and calculator.get_recommended_grade() == "2")


def _check_it(module: ModuleType) -> bool:
    return bool(module.ITCalculator.bytes_to_mib(1024**2) == 1)


@dataclass(frozen=True)
class ModuleSpec:
    """Ein Branchenmodul, das die Anwendung kennt und freischalten darf."""

    key: str
    title: str
    check: Callable[[ModuleType], bool]


OPTIONAL_MODULES: tuple[ModuleSpec, ...] = (
    ModuleSpec(MOD_CREDIT, "Kreditberechnung", _check_credit),
    ModuleSpec(MOD_FINANCE, "Finanzberechnungen", _check_finance),
    ModuleSpec(MOD_GRADES, "Notenberechnung", _check_grades),
    ModuleSpec(MOD_IT, "IT-Berechnung", _check_it),
)


def registry_path() -> Path:
    """Ablage neben der .exe, im Quellcode-Betrieb im Projektordner."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / REGISTRY_FILE
    return Path(__file__).resolve().parents[2] / REGISTRY_FILE


def _import(key: str) -> ModuleType | None:
    name = f"{PACKAGE}.{key}"
    try:
        found = importlib.util.find_spec(name)
    except ModuleNotFoundError:
        return None
    if found is None:
        return None
    return importlib.import_module(name)


def check_module(spec: ModuleSpec) -> str:
    """Prüft, ob die Moduldatei vorhanden ist und mit einer Beispielrechnung funktioniert."""
    try:
        module = _import(spec.key)
    except Exception:
        return STATUS_BROKEN
    if module is None:
        return STATUS_MISSING
    try:
        works = spec.check(module)
    except Exception:
        return STATUS_BROKEN
    return STATUS_ACTIVE if works else STATUS_BROKEN


def save_statuses(path: Path, specs: Sequence[ModuleSpec], statuses: dict[str, str]) -> None:
    checked_on = datetime.now().isoformat(timespec="seconds")
    rows = [(spec.key, spec.title, statuses[spec.key], checked_on) for spec in specs]
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        with connection:
            connection.execute("DELETE FROM MODULES;")
            connection.executemany("INSERT INTO MODULES VALUES (?, ?, ?, ?);", rows)
    finally:
        connection.close()


def register_modules(
    path: Path | None = None, specs: Sequence[ModuleSpec] = OPTIONAL_MODULES
) -> dict[str, str]:
    """Wird bei der Installation aufgerufen: prüfen und das Ergebnis dauerhaft speichern."""
    statuses = {spec.key: check_module(spec) for spec in specs}
    save_statuses(path or registry_path(), specs, statuses)
    return statuses


def registered_modules(path: Path) -> set[str] | None:
    """Liefert die freigeschalteten Module oder None, wenn noch nicht registriert wurde."""
    if not path.exists():
        return None
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            "SELECT MODULE FROM MODULES WHERE STATUS = ?;", (STATUS_ACTIVE,)
        ).fetchall()
    except sqlite3.DatabaseError:
        return None
    finally:
        connection.close()
    return {row[0] for row in rows}


def load_modules(
    path: Path | None = None, specs: Sequence[ModuleSpec] = OPTIONAL_MODULES
) -> dict[str, ModuleType]:
    """Lädt beim Programmstart nur die registrierten Module, ohne sie erneut zu prüfen."""
    path = path or registry_path()
    active = registered_modules(path)
    if active is None:
        statuses = {spec.key: check_module(spec) for spec in specs}
        with contextlib.suppress(sqlite3.Error):
            save_statuses(path, specs, statuses)
        active = {key for key, status in statuses.items() if status == STATUS_ACTIVE}

    modules = {}
    for spec in specs:
        if spec.key not in active:
            continue
        try:
            module = _import(spec.key)
        except Exception:
            continue
        if module is not None:
            modules[spec.key] = module
    return modules


def import_all(specs: Sequence[ModuleSpec] = OPTIONAL_MODULES) -> dict[str, ModuleType]:
    """Alle vorhandenen Module ohne Register, z. B. für Tests."""
    modules = {}
    for spec in specs:
        module = _import(spec.key)
        if module is not None:
            modules[spec.key] = module
    return modules
