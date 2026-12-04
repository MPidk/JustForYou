"""
PyInstaller-Spezifikation für die Basis der Auslieferung.

Aufruf im Projektordner:  pyinstaller justforyou.spec
Ergebnis in dist/:
- JustForYou/ mit JustForYou.exe und den Bibliotheken, aber ohne Branchenmodule,
- branchenmodule/ mit allen Branchenmodulen als einzelne .pyc-Dateien (Modulpool)
  und modules.json (Schlüssel, Titel, Reihenfolge für den Konfigurator).
Der Konfigurator legt daraus nur die gewählten Module in den Ordner
JustForYou/branchenmodule des Installers; nicht gewählte werden nicht ausgeliefert.
Was die Module aus der Standardbibliothek brauchen (z. B. json, urllib), kommt
trotzdem in die .exe.
"""

import ast
import json
import py_compile
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from modulregister.registry import PACKAGE, known_modules

RESOURCE_PACKAGES = ("mainwindow", "db_encryption", "eingabemodul")
APP_ICON = SRC / "mainwindow" / "ui" / "icons" / "app-icon.ico"
RESOURCE_SUFFIXES = {".ui", ".qss", ".ttf", ".otf", ".svg", ".png", ".ico", ".txt"}

MODULE_FILES = sorted((SRC / PACKAGE).glob("mod_*.py"))
EXCLUDED = [f"{PACKAGE}.{path.stem}" for path in MODULE_FILES]


def imports_of(path):
    """Alle Module, die eine Datei importiert (ohne relative Importe)."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.add(node.module)
    return found


HIDDEN_IMPORTS = sorted(
    name
    for name in set().union(*(imports_of(path) for path in MODULE_FILES))
    if name.split(".")[0] != PACKAGE
)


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


def build_module_pool(target):
    """Alle Branchenmodule als .pyc (passend zu diesem Python) und die Modulliste in den Pool."""
    target.mkdir(parents=True, exist_ok=True)
    listing = [
        {"key": spec.key, "title": spec.title, "order": spec.order} for spec in known_modules()
    ]
    text = json.dumps({"modules": listing}, ensure_ascii=False, indent=2)
    (target / "modules.json").write_text(text + "\n", encoding="utf-8")
    for path in MODULE_FILES:
        py_compile.compile(
            str(path),
            cfile=str(target / f"{path.stem}.pyc"),
            doraise=True,
            invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
        )
    return sorted(item.name for item in target.glob("*.pyc"))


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
    icon=str(APP_ICON),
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
MODULE_POOL = build_module_pool(Path(DISTPATH) / PACKAGE)
