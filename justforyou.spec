"""
PyInstaller-Spezifikation für die Auslieferung als Ordner mit JustForYou.exe.

Aufruf im Projektordner:  pyinstaller justforyou.spec
Eingebunden werden nur die Branchenmodule aus
src/modulregister/build_config.py, alle anderen werden ausgeschlossen.
"""

import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from modulregister.build_config import CUSTOMER_MODULES
from modulregister.registry import PACKAGE, validate_selection

RESOURCE_PACKAGES = ("mainwindow", "db_encryption", "eingabemodul")
RESOURCE_SUFFIXES = {".ui", ".qss", ".ttf", ".otf", ".svg", ".png", ".ico", ".txt"}

SELECTED = [spec.key for spec in validate_selection(CUSTOMER_MODULES)]
AVAILABLE = sorted(path.stem for path in (SRC / PACKAGE).glob("mod_*.py"))
MISSING = [key for key in SELECTED if key not in AVAILABLE]
if MISSING:
    raise SystemExit(f"Gewählte Branchenmodule fehlen: {', '.join(MISSING)}")

HIDDEN_IMPORTS = [f"{PACKAGE}.{key}" for key in SELECTED]
EXCLUDED = [f"{PACKAGE}.{key}" for key in AVAILABLE if key not in SELECTED]


def resource_files():
    found = []
    for package in RESOURCE_PACKAGES:
        folder = SRC / package
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.suffix.lower() in RESOURCE_SUFFIXES:
                found.append((str(path), path.parent.relative_to(SRC).as_posix()))
    return found


analysis = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(SRC)],
    datas=resource_files(),
    hiddenimports=HIDDEN_IMPORTS,
    excludes=EXCLUDED,
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="JustForYou",
    console=False,
    upx=False,
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    upx=False,
    name="JustForYou",
)
