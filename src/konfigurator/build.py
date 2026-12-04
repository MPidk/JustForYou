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
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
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
STAGE_SHARE = 20
PACK_SHARE = 90
ERROR_LINES = 20
NSIS_FILE_LINE = 'File: "'
NSIS_WRITE_LINE = "Processed "
NSIS_SIZE = re.compile(r"(\d+) bytes\s*$")
STAGE_TEXT = "Dateien werden zusammengestellt …"
PACK_TEXT = "Dateien werden in den Installer gepackt …"
WRITE_TEXT = "Installer wird komprimiert und gespeichert …"
DONE_TEXT = "Fertig."

Progress = Callable[[int, str], None]
"""Fortschritt in Prozent (0–100) mit kurzem Text zur aktuellen Phase."""


class BuildError(RuntimeError):
    """Der Installer ließ sich nicht bauen (Build-Ordner, Modul oder NSIS fehlt, NSIS-Fehler)."""


@dataclass(frozen=True)
class ModuleChoice:
    """Ein Branchenmodul im Modulpool: Schlüssel und Titel für die Auswahl."""

    key: str
    title: str


def is_bundled() -> bool:
    """True in der Konfigurator-.exe, die Basis, Modulpool und NSIS selbst mitbringt."""
    return bool(getattr(sys, "frozen", False))


def default_dist() -> Path:
    """
    Build-Ordner mit Basis und Modulpool.

    In der Konfigurator-.exe ist das ihr entpackter Inhalt (``sys._MEIPASS``),
    im Quellcode der Ordner ``dist`` im Projektordner.
    """
    if is_bundled():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[2] / "dist"


def default_makensis() -> Path | None:
    """
    ``makensis.exe``: ``JFY_MAKENSIS``, sonst mitgeliefert, sonst aus dem Suchpfad.

    Mitgeliefert heißt im Ordner ``nsis`` des Build-Ordners (in der .exe enthalten).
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


def stage(
    dist: Path, delivery: Delivery, target: Path, progress: Progress | None = None
) -> Path:
    """
    Basis per copytree mit Fortschritt je Datei, nur gewählte Module in den Pool, lieferung.json.

    Inhalt: die Basis, nur die gewählten Moduldateien im Ordner
    ``branchenmodule`` und ``lieferung.json``. ``progress`` erhält beim
    Kopieren 0 bis ``STAGE_SHARE`` Prozent.
    """
    check_dist(dist)
    missing = [key for key in delivery.modules if not module_file(dist, key).is_file()]
    if missing:
        raise BuildError(f"Im Modulpool fehlen: {', '.join(missing)}.")
    report = progress or _quiet
    total = max(1, sum(1 for path in (dist / BASE_NAME).rglob("*") if path.is_file()))
    copied = 0

    def copy(source: str, destination: str) -> object:
        """Datei kopieren und den Fortschritt melden."""
        nonlocal copied
        copied += 1
        report(copied * STAGE_SHARE // total, STAGE_TEXT)
        return shutil.copy2(source, destination)

    app = target / BASE_NAME
    shutil.copytree(dist / BASE_NAME, app, copy_function=copy)
    modules = app / POOL_NAME
    if modules.exists():
        shutil.rmtree(modules)
    modules.mkdir()
    for key in delivery.modules:
        shutil.copy2(module_file(dist, key), modules / f"{key}{MODULE_SUFFIX}")
    save_delivery(delivery, app / DELIVERY_FILE)
    report(STAGE_SHARE, STAGE_TEXT)
    return app


def _quiet(_percent: int, _text: str) -> None:
    """Fortschritt ohne Anzeige."""


def module_file(dist: Path, key: str) -> Path:
    """Datei eines Moduls im Modulpool."""
    return dist / POOL_NAME / f"{key}{MODULE_SUFFIX}"


def nsis_script(app: Path, output: Path) -> str:
    """
    Installer-Skript aus der Vorlage für den Arbeitsordner ``app``.

    Die Pfade stehen unverändert darin: ``OutFile`` und ``File`` nehmen ein
    ``$`` wörtlich (z. B. Netzwerkfreigaben wie ``d23name$``), ein verdoppeltes
    ``$$`` dagegen nicht.
    """
    script = TEMPLATE.read_text(encoding="utf-8")
    return script.replace("@APP_DIR@", str(app)).replace("@OUTPUT@", str(output))


def nsis_file_size(line: str) -> int:
    """
    Größe der Datei aus einer Zeile ``File: "name" [gepackt/]größe bytes`` von makensis.

    Der Fortschritt richtet sich nach den Bytes, weil große Dateien (Qt) die
    meiste Zeit zum Komprimieren brauchen; ohne Zahl zählt die Zeile nicht.
    """
    match = NSIS_SIZE.search(line)
    return int(match.group(1)) if match else 0


def run_makensis(command: list[str], on_line: Callable[[str], None]) -> tuple[int, str]:
    """``makensis`` ausführen, jede Ausgabezeile an ``on_line``; Rückgabe: Code und Ausgabe."""
    lines: list[str] = []
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        assert process.stdout is not None
        for line in process.stdout:
            lines.append(line.rstrip())
            on_line(line)
    return process.returncode, "\n".join(lines)


def build_installer(
    dist: Path,
    delivery: Delivery,
    output: Path,
    makensis: Path | None,
    progress: Progress | None = None,
) -> Path:
    """
    Stage im Temp-Ordner, .nsi schreiben, makensis /V4 starten, Ausgabe als Fortschritt, kopieren.

    Arbeitsordner, Skript und der Installer selbst entstehen in einem lokalen
    temporären Ordner; erst der fertige Installer wird nach ``output`` kopiert
    (auch auf Netzlaufwerke). Fehler von NSIS kommen mit dem Ende seiner
    Ausgabe, ein nicht beschreibbares Ziel mit Pfad als ``BuildError``.
    ``progress(prozent, text)`` meldet den Fortschritt: Kopieren, Dateien in
    NSIS (je Zeile ``File: "…"``), Komprimieren, fertig.
    """
    report = progress or _quiet
    if makensis is None or not makensis.is_file():
        raise BuildError("NSIS (makensis.exe) wurde nicht gefunden.")
    with tempfile.TemporaryDirectory(prefix="jfy-installer-") as folder:
        app = stage(dist, delivery, Path(folder), report)
        total = max(1, sum(path.stat().st_size for path in app.rglob("*") if path.is_file()))
        built = Path(folder) / DEFAULT_OUTPUT
        script = Path(folder) / "installer.nsi"
        script.write_text(nsis_script(app, built), encoding="utf-8-sig")
        added = 0

        def follow(line: str) -> None:
            """Ausgabezeile von NSIS lesen und daraus den Fortschritt melden."""
            nonlocal added
            if line.startswith(NSIS_FILE_LINE):
                added += nsis_file_size(line)
                share = min(added, total) * (PACK_SHARE - STAGE_SHARE) // total
                report(STAGE_SHARE + share, PACK_TEXT)
            elif line.startswith(NSIS_WRITE_LINE):
                report(PACK_SHARE, WRITE_TEXT)

        code, text = run_makensis(
            [str(makensis), "/V4", "/INPUTCHARSET", "UTF8", str(script)], follow
        )
        if code != 0 or not built.is_file():
            details = "\n".join(text.strip().splitlines()[-ERROR_LINES:])
            raise BuildError(f"NSIS meldet einen Fehler (Code {code}):\n{details}")
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(built, output)
        except OSError as error:
            raise BuildError(
                f"Der Installer lässt sich nicht nach {output} schreiben: {error}"
            ) from error
    report(100, DONE_TEXT)
    return output
