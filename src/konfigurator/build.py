"""
Installer für einen Endkunden bauen, ohne Qt.

Grundlage ist der Build aus ``justforyou.spec`` (Ordner ``dist``): die Basis
``JustForYou`` ohne Branchenmodule und der Modulpool ``branchenmodule``. Für
einen Endkunden kommen in einen Arbeitsordner die Basis, nur die gewählten
Moduldateien und ``lieferung.json``; daraus erzeugt NSIS (``makensis``) mit der
Vorlage ``ui/installer.nsi`` einen Installer. Installiert wird nur für den
angemeldeten Benutzer, ohne Administratorrechte.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from auslieferung.delivery import DELIVERY_FILE, Delivery, save_delivery

BASE_NAME = "JustForYou"
POOL_NAME = "branchenmodule"
MODULE_LIST = "modules.json"
MODULE_SUFFIX = ".pyc"
EXE_NAME = "JustForYou.exe"
MAKENSIS_ENV = "JFY_MAKENSIS"
MAKENSIS_NAME = "makensis.exe"
TEMPLATE = Path(__file__).resolve().parent / "ui" / "installer.nsi"
DEFAULT_OUTPUT = "JustForYou-Setup.exe"


class BuildError(RuntimeError):
    """Der Installer ließ sich nicht bauen (Build-Ordner, Modul oder NSIS fehlt, NSIS-Fehler)."""


@dataclass(frozen=True)
class ModuleChoice:
    """Ein Branchenmodul im Modulpool: Schlüssel und Titel für die Auswahl."""

    key: str
    title: str


def default_dist() -> Path:
    """Build-Ordner: neben der Konfigurator-.exe, im Quellcode ``dist`` im Projektordner."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2] / "dist"


def default_makensis() -> Path | None:
    """
    ``makensis.exe``: ``JFY_MAKENSIS``, sonst mitgeliefert, sonst aus dem Suchpfad.

    Mitgeliefert heißt im Ordner ``nsis`` neben der Konfigurator-.exe.
    """
    configured = os.environ.get(MAKENSIS_ENV)
    if configured:
        return Path(configured)
    bundled = default_dist() / "nsis" / MAKENSIS_NAME
    if bundled.is_file():
        return bundled
    found = shutil.which("makensis")
    return Path(found) if found else None


def pool_modules(dist: Path) -> tuple[ModuleChoice, ...]:
    """
    Module im Modulpool, in der Reihenfolge der Modulliste.

    ``modules.json`` (vom Build) liefert die Titel; fehlt sie, gilt der
    Dateiname. Nur Module, deren Datei im Pool liegt, stehen zur Wahl.
    """
    pool = dist / POOL_NAME
    present = {path.stem for path in pool.glob(f"mod_*{MODULE_SUFFIX}")}
    listed: list[ModuleChoice] = []
    try:
        data = json.loads((pool / MODULE_LIST).read_text(encoding="utf-8"))
        listed = [ModuleChoice(str(item["key"]), str(item["title"])) for item in data["modules"]]
    except (OSError, ValueError, KeyError, TypeError):
        listed = []
    chosen = [choice for choice in listed if choice.key in present]
    known = {choice.key for choice in chosen}
    chosen += [ModuleChoice(key, key) for key in sorted(present - known)]
    return tuple(chosen)


def check_dist(dist: Path) -> None:
    """Fehler, wenn im Build-Ordner Basis oder Modulpool fehlen."""
    if not (dist / BASE_NAME / EXE_NAME).is_file():
        raise BuildError(f"Im Build-Ordner {dist} fehlt {BASE_NAME}\\{EXE_NAME}.")
    if not (dist / POOL_NAME).is_dir():
        raise BuildError(f"Im Build-Ordner {dist} fehlt der Modulpool {POOL_NAME}.")


def stage(dist: Path, delivery: Delivery, target: Path) -> Path:
    """
    Arbeitsordner für einen Endkunden anlegen und zurückgeben.

    Inhalt: die Basis, nur die gewählten Moduldateien im Ordner
    ``branchenmodule`` und ``lieferung.json``.
    """
    check_dist(dist)
    missing = [key for key in delivery.modules if not module_file(dist, key).is_file()]
    if missing:
        raise BuildError(f"Im Modulpool fehlen: {', '.join(missing)}.")
    app = target / BASE_NAME
    shutil.copytree(dist / BASE_NAME, app)
    modules = app / POOL_NAME
    if modules.exists():
        shutil.rmtree(modules)
    modules.mkdir()
    for key in delivery.modules:
        shutil.copy2(module_file(dist, key), modules / f"{key}{MODULE_SUFFIX}")
    save_delivery(delivery, app / DELIVERY_FILE)
    return app


def module_file(dist: Path, key: str) -> Path:
    """Datei eines Moduls im Modulpool."""
    return dist / POOL_NAME / f"{key}{MODULE_SUFFIX}"


def nsis_text(value: Path) -> str:
    """Pfad für ein NSIS-Skript in Anführungszeichen (``$`` verdoppelt)."""
    return str(value).replace("$", "$$")


def nsis_script(app: Path, output: Path) -> str:
    """Installer-Skript aus der Vorlage für den Arbeitsordner ``app``."""
    script = TEMPLATE.read_text(encoding="utf-8")
    return script.replace("@APP_DIR@", nsis_text(app)).replace("@OUTPUT@", nsis_text(output))


def build_installer(
    dist: Path, delivery: Delivery, output: Path, makensis: Path | None
) -> Path:
    """
    Installer ``output`` für ``delivery`` bauen und den Pfad zurückgeben.

    Arbeitsordner und Skript liegen in einem temporären Ordner, der danach
    gelöscht wird. Fehler von NSIS kommen mit dessen Ausgabe als ``BuildError``.
    """
    if makensis is None or not makensis.is_file():
        raise BuildError("NSIS (makensis.exe) wurde nicht gefunden.")
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="jfy-installer-") as folder:
        app = stage(dist, delivery, Path(folder))
        script = Path(folder) / "installer.nsi"
        script.write_text(nsis_script(app, output), encoding="utf-8-sig")
        result = subprocess.run(
            [str(makensis), "/V2", "/INPUTCHARSET", "UTF8", str(script)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    if result.returncode != 0 or not output.is_file():
        details = (result.stdout + result.stderr).strip()
        raise BuildError(f"NSIS meldet einen Fehler (Code {result.returncode}):\n{details}")
    return output
