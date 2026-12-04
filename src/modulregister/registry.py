"""
Modulregister: welche Branchenmodule beim Programmstart geladen werden.

Die .exe enthält keine Branchenmodule. Ausgeliefert werden nur die gewählten,
als einzelne Dateien im Ordner ``branchenmodule`` neben der .exe (höchstens
drei); nicht gewählte Module sind beim Endkunden gar nicht vorhanden. Gibt es
eine Lieferkonfiguration, nennt sie die Auswahl (``main.py``). Beim Start aus
dem Quellcode gelten alle bekannten Module ohne Grenze (Entwicklungsbetrieb),
außer ``JFY_MODULES`` stellt eine Kundenauswahl nach. Geladen wird ein Modul
nur, wenn es gewählt, vorhanden und im Selbsttest korrekt ist.
Bekannt ist jede Datei ``mod_*.py`` (in der .exe auch ``mod_*.pyc``) im Paket
``branchenmodule``; Titel und
Reihenfolge stammen aus dem Modul selbst. Der Selbsttest nutzt ausschließlich die
Schnittstelle ``branch_module()``: Der Schlüssel muss dem Dateinamen entsprechen,
und jedes ``example`` der Funktionen muss stimmen (``self_test``).
``modules.db`` ist nur das Protokoll von ``--register-modules`` und schaltet
keine Module frei.
"""

import importlib
import importlib.util
import os
import pkgutil
import sqlite3
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import ModuleType

from grundrechner.mod_calcbase import BranchModule, to_decimal
from modulregister.build_config import MAX_BRANCH_MODULES

PACKAGE = "branchenmodule"
FACTORY = "branch_module"
REGISTRY_FILE = "modules.db"
MODULES_ENV = "JFY_MODULES"

STATUS_ACTIVE = "aktiv"
STATUS_MISSING = "fehlt"
STATUS_BROKEN = "fehlerhaft"
STATUS_REASONS = {
    STATUS_MISSING: "Die Moduldatei fehlt.",
    STATUS_BROKEN: "Das Modul lädt nicht oder rechnet seine Beispielrechnung falsch.",
}
FAILURE_INTRO = "Diese Branchenmodule konnten nicht geladen werden und fehlen im Programm:"
FAILURE_HINT = (
    "Alle anderen Funktionen stehen zur Verfügung. Bitte wenden Sie sich an Ihren Anbieter."
)
MODULE_PREFIX = "mod_"
MODULE_SUFFIXES = (".py", ".pyc")
UNKNOWN_ORDER = 10_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS MODULES (
    MODULE TEXT NOT NULL PRIMARY KEY,
    TITLE TEXT NOT NULL,
    STATUS TEXT NOT NULL,
    CHECKED_ON TEXT NOT NULL
);
"""


class ModuleSelectionError(ValueError):
    """Die Modulauswahl ist ungültig: unbekannter Schlüssel, doppelt oder zu viele Module."""


def self_test(module: BranchModule) -> bool:
    """
    Generischer Selbsttest eines Moduls.

    Jede Funktion mit ``example`` muss genau den erwarteten Wert liefern, und
    mindestens eine Funktion muss ein Beispiel haben.
    """
    examples = [
        (function, function.example)
        for function in module.all_functions()
        if function.example is not None
    ]
    for function, (inputs, expected) in examples:
        result = function.run([to_decimal(value) for value in inputs])
        if result.value != to_decimal(expected):
            return False
    return bool(examples)


@dataclass(frozen=True)
class ModuleSpec:
    """Ein Branchenmodul, das die Anwendung kennt, mit seinem Selbsttest."""

    key: str
    title: str = ""
    check: Callable[[BranchModule], bool] = self_test
    order: int = UNKNOWN_ORDER


def module_keys() -> tuple[str, ...]:
    """
    .exe: mod_*.py/.pyc im Modulordner neben der .exe; Quellcode: pkgutil.iter_modules des Pakets.

    In der .exe zählen die Dateien ``mod_*.py``/``mod_*.pyc`` im Ordner
    ``module_folder()`` neben der .exe, also genau die ausgelieferten Module.
    """
    if is_frozen():
        use_module_folder()
        folder = module_folder()
        if not folder.is_dir():
            return ()
        stems = {
            path.stem
            for path in folder.iterdir()
            if path.is_file()
            and path.suffix in MODULE_SUFFIXES
            and path.stem.startswith(MODULE_PREFIX)
        }
        return tuple(sorted(stems))
    try:
        package = importlib.import_module(PACKAGE)
    except ImportError:
        return ()
    names = (info.name for info in pkgutil.iter_modules(package.__path__))
    return tuple(sorted(name for name in names if name.startswith(MODULE_PREFIX)))


def _describe(key: str) -> ModuleSpec:
    """Titel und Reihenfolge aus dem Modul selbst; ein defektes Modul heißt wie seine Datei."""
    try:
        instance = getattr(importlib.import_module(f"{PACKAGE}.{key}"), FACTORY)()
    except Exception:
        return ModuleSpec(key, key)
    if not isinstance(instance, BranchModule):
        return ModuleSpec(key, key)
    return ModuleSpec(key, instance.title or key, order=instance.order)


def known_modules() -> tuple[ModuleSpec, ...]:
    """Alle vorhandenen Branchenmodule, sortiert nach ``order`` und Schlüssel."""
    specs = (_describe(key) for key in module_keys())
    return tuple(sorted(specs, key=lambda spec: (spec.order, spec.key)))


def _specs(specs: Sequence[ModuleSpec] | None) -> Sequence[ModuleSpec]:
    """Übergebene Modulliste, sonst alle bekannten Module."""
    return known_modules() if specs is None else specs


def is_frozen() -> bool:
    """True in der mit PyInstaller gebauten .exe."""
    return bool(getattr(sys, "frozen", False))


def exe_folder() -> Path:
    """Ordner der .exe (nur in der .exe sinnvoll)."""
    return Path(sys.executable).resolve().parent


def module_folder() -> Path:
    """Ordner der ausgelieferten Branchenmodule neben der .exe."""
    return exe_folder() / PACKAGE


def use_module_folder() -> None:
    """
    In der .exe den Ordner der .exe in den Suchpfad aufnehmen.

    Dann findet ``import branchenmodule.<key>`` die ausgelieferten Dateien im
    Ordner ``branchenmodule`` daneben (Namespace-Paket).
    """
    if not is_frozen():
        return
    folder = str(exe_folder())
    if folder not in sys.path:
        sys.path.insert(0, folder)


def registry_path() -> Path:
    """Ablage neben der .exe, im Quellcode-Betrieb im Projektordner."""
    if is_frozen():
        return exe_folder() / REGISTRY_FILE
    return Path(__file__).resolve().parents[2] / REGISTRY_FILE


def development_mode() -> bool:
    """
    True beim Start aus dem Quellcode ohne ``JFY_MODULES``.

    Dann gelten alle bekannten Module ohne Grenze, damit beim Entwickeln jedes
    Modul sichtbar ist, ohne die Build-Konfiguration zu ändern.
    """
    return not is_frozen() and os.environ.get(MODULES_ENV) is None


def selected_keys(specs: Sequence[ModuleSpec] | None = None) -> tuple[str, ...]:
    """
    Gewählte Module, wenn keine Lieferkonfiguration sie nennt.

    In der .exe gelten die ausgelieferten Module neben der .exe (in der
    Reihenfolge der Module). Im Quellcode-Betrieb simuliert die
    Umgebungsvariable ``JFY_MODULES`` (kommagetrennt) eine Kundenauswahl; ohne
    sie gelten alle Module aus ``specs`` in fester Reihenfolge
    (Entwicklungsbetrieb).
    """
    if is_frozen():
        return tuple(spec.key for spec in _specs(specs))
    raw = os.environ.get(MODULES_ENV)
    if raw is None:
        return tuple(spec.key for spec in _specs(specs))
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def selection_limit() -> int | None:
    """Höchstzahl der Branchenmodule; None (keine Grenze) im Entwicklungsbetrieb."""
    return None if development_mode() else MAX_BRANCH_MODULES


def validate_selection(
    keys: Sequence[str],
    specs: Sequence[ModuleSpec] | None = None,
    limit: int | None = MAX_BRANCH_MODULES,
) -> tuple[ModuleSpec, ...]:
    """
    Schlüssel in den ModuleSpecs nachschlagen; Fehler bei unbekannten, doppelten, zu vielen Modulen.

    ``limit`` ist die Höchstzahl der Module, None bedeutet keine Grenze.
    """
    known = {spec.key: spec for spec in _specs(specs)}
    unknown = [key for key in keys if key not in known]
    if unknown:
        raise ModuleSelectionError(
            f"Unbekannte Branchenmodule: {', '.join(unknown)}. "
            f"Erlaubt sind: {', '.join(known)}."
        )
    duplicates = sorted({key for key in keys if list(keys).count(key) > 1})
    if duplicates:
        raise ModuleSelectionError(f"Doppelt gewählte Branchenmodule: {', '.join(duplicates)}.")
    if limit is not None and len(keys) > limit:
        raise ModuleSelectionError(
            f"Je Kunde sind höchstens {limit} Branchenmodule erlaubt, "
            f"gewählt sind {len(keys)}: {', '.join(keys)}."
        )
    return tuple(known[key] for key in keys)


def _chosen(
    selection: Sequence[str] | None, specs: Sequence[ModuleSpec] | None
) -> tuple[ModuleSpec, ...]:
    """
    Ausdrückliche Auswahl mit Grenze, sonst ``selected_keys()`` mit ``selection_limit()``.

    In der .exe kennt das Register nur die ausgelieferten Moduldateien. Ein
    gewähltes Modul (``mod_*``), dessen Datei fehlt, gilt dort deshalb als
    fehlend statt als unbekannt: Der Start meldet es und läuft weiter.
    """
    specs = _specs(specs)
    if selection is None:
        return validate_selection(selected_keys(specs), specs, selection_limit())
    if is_frozen():
        present = {spec.key for spec in specs}
        absent = [
            ModuleSpec(key, key)
            for key in dict.fromkeys(selection)
            if key not in present and key.startswith(MODULE_PREFIX)
        ]
        specs = (*specs, *absent)
    return validate_selection(selection, specs)


def _import(key: str) -> ModuleType | None:
    """Modul aus dem Modulordner laden; None, wenn es fehlt."""
    use_module_folder()
    name = f"{PACKAGE}.{key}"
    try:
        found = importlib.util.find_spec(name)
    except ModuleNotFoundError:
        return None
    if found is None:
        return None
    return importlib.import_module(name)


def _instantiate(spec: ModuleSpec) -> tuple[str, BranchModule | None]:
    """Modul laden, erzeugen und prüfen; liefert Status und Instanz."""
    try:
        module = _import(spec.key)
    except Exception:
        return STATUS_BROKEN, None
    if module is None:
        return STATUS_MISSING, None
    try:
        instance = getattr(module, FACTORY)()
        works = (
            isinstance(instance, BranchModule)
            and instance.key == spec.key
            and bool(spec.check(instance))
        )
    except Exception:
        return STATUS_BROKEN, None
    if not works:
        return STATUS_BROKEN, None
    return STATUS_ACTIVE, instance


def check_module(spec: ModuleSpec) -> str:
    """Prüft, ob die Moduldatei vorhanden ist und ihren Selbsttest besteht."""
    return _instantiate(spec)[0]


def load_branch_modules(
    selection: Sequence[str] | None = None, specs: Sequence[ModuleSpec] | None = None
) -> dict[str, BranchModule]:
    """
    Branchenmodule für das Hauptfenster.

    Ohne ``selection`` gilt ``selected_keys()``, im Entwicklungsbetrieb also
    alle Module. Geladen werden nur gewählte Module, die vorhanden sind und den
    Selbsttest bestehen, in der Reihenfolge der Auswahl. ``modules.db`` wird
    dabei weder gelesen noch geschrieben.
    """
    return load_modules(selection, specs).modules


@dataclass(frozen=True)
class LoadedModules:
    """Lauffähige Module für das Hauptfenster und gewählte Module, die nicht laufen."""

    modules: dict[str, BranchModule]
    failed: tuple[tuple[ModuleSpec, str], ...] = ()


def load_modules(
    selection: Sequence[str] | None = None, specs: Sequence[ModuleSpec] | None = None
) -> LoadedModules:
    """
    Wie ``load_branch_modules``, merkt sich aber jedes gewählte Modul, das nicht lädt.

    ``failed`` enthält dazu den Status (``STATUS_MISSING`` oder ``STATUS_BROKEN``),
    damit der Programmstart es melden kann, statt das Modul still wegzulassen.
    """
    modules: dict[str, BranchModule] = {}
    failed: list[tuple[ModuleSpec, str]] = []
    for spec in _chosen(selection, specs):
        status, instance = _instantiate(spec)
        if instance is None:
            failed.append((spec, status))
        else:
            modules[spec.key] = instance
    return LoadedModules(modules, tuple(failed))


def failure_message(failed: Sequence[tuple[ModuleSpec, str]]) -> str:
    """Hinweistext für gewählte Module, die nicht geladen wurden; leer, wenn alle laufen."""
    if not failed:
        return ""
    lines = []
    for spec, status in failed:
        name = spec.key if spec.title in ("", spec.key) else f"{spec.title} ({spec.key})"
        lines.append(f"• {name}: {STATUS_REASONS.get(status, status)}")
    return "\n".join([FAILURE_INTRO, *lines, "", FAILURE_HINT])


def save_statuses(path: Path, specs: Sequence[ModuleSpec], statuses: dict[str, str]) -> None:
    """Prüfergebnis in ``modules.db`` schreiben (nur Protokoll)."""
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
    path: Path | None = None,
    *,
    selection: Sequence[str] | None = None,
    specs: Sequence[ModuleSpec] | None = None,
) -> dict[str, str]:
    """Bei der Installation: gewählte Module prüfen und das Ergebnis protokollieren."""
    chosen = _chosen(selection, specs)
    statuses = {spec.key: check_module(spec) for spec in chosen}
    save_statuses(path or registry_path(), chosen, statuses)
    return statuses


def import_all(specs: Sequence[ModuleSpec] | None = None) -> dict[str, ModuleType]:
    """Alle vorhandenen Moduldateien ohne Auswahl und Selbsttest, z. B. für Tests."""
    modules = {}
    for spec in _specs(specs):
        module = _import(spec.key)
        if module is not None:
            modules[spec.key] = module
    return modules


def all_branch_modules(specs: Sequence[ModuleSpec] | None = None) -> dict[str, BranchModule]:
    """Alle vorhandenen Module über ``branch_module()``, ohne Auswahl und Limit (Tests)."""
    return {key: getattr(module, FACTORY)() for key, module in import_all(specs).items()}
