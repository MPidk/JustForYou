"""
PyInstaller-Spezifikation für den Konfigurator als eine einzige .exe.

Aufruf im Projektordner, nach ``pyinstaller justforyou.spec``:

    $env:JFY_NSIS_DIR = "<Ordner mit makensis.exe>"
    pyinstaller konfigurator.spec

Ergebnis: dist/JustForYou-Konfigurator.exe. Sie enthält alles, was unser Kunde
braucht: die Basis (dist/JustForYou), den Modulpool (dist/branchenmodule) und
NSIS. Beim Start entpackt sie sich in einen temporären Ordner; dort findet
``konfigurator.build`` Basis, Pool und ``nsis/makensis.exe``.
"""

import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
SRC = ROOT / "src"
DIST = Path(DISTPATH)
sys.path.insert(0, str(SRC))

from konfigurator.build import BASE_NAME, EXE_NAME, MAKENSIS_NAME, POOL_NAME
from modulregister.registry import PACKAGE

RESOURCE_PACKAGES = ("mainwindow", "db_encryption", "eingabemodul", "konfigurator")
RESOURCE_SUFFIXES = {".ui", ".qss", ".ttf", ".otf", ".svg", ".png", ".ico", ".txt", ".nsi"}
NSIS_SKIP = {"Docs", "Examples", "NSIS.chm"}


def nsis_dir():
    """NSIS-Ordner aus JFY_NSIS_DIR oder aus dem Ordner von JFY_MAKENSIS."""
    configured = os.environ.get("JFY_NSIS_DIR")
    if not configured and os.environ.get("JFY_MAKENSIS"):
        configured = str(Path(os.environ["JFY_MAKENSIS"]).parent)
    if not configured or not (Path(configured) / MAKENSIS_NAME).is_file():
        raise SystemExit("NSIS fehlt: JFY_NSIS_DIR auf den Ordner mit makensis.exe setzen.")
    return Path(configured)


def resource_files():
    found = []
    for package in RESOURCE_PACKAGES:
        folder = SRC / package
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.suffix.lower() in RESOURCE_SUFFIXES:
                found.append((str(path), path.parent.relative_to(SRC).as_posix()))
    return found


def bundled_folders():
    """Basis, Modulpool und NSIS als Ordner in der .exe."""
    if not (DIST / BASE_NAME / EXE_NAME).is_file() or not (DIST / POOL_NAME).is_dir():
        raise SystemExit("Zuerst die Basis bauen: pyinstaller justforyou.spec")
    nsis = nsis_dir()
    folders = [(str(DIST / BASE_NAME), BASE_NAME), (str(DIST / POOL_NAME), POOL_NAME)]
    for item in sorted(nsis.iterdir()):
        if item.name in NSIS_SKIP:
            continue
        target = "nsis" if item.is_file() else f"nsis/{item.name}"
        folders.append((str(item), target))
    return folders


analysis = Analysis(
    [str(ROOT / "konfigurator_main.py")],
    pathex=[str(SRC)],
    datas=resource_files() + bundled_folders(),
    excludes=[PACKAGE],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="JustForYou-Konfigurator",
    console=False,
    upx=False,
)
