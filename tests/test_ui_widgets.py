"""Widgets aus den .ui-Dateien: annotiert, in der .ui vorhanden und vom richtigen Typ (B-016)."""

import inspect
import re
import sys
import typing
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PyQt6 import QtGui, QtWidgets

from database.storage import DATA_DIR_ENV
from db_encryption import history_lock
from db_encryption.history_lock import HistoryLock
from eingabemodul import side_calculator
from eingabemodul.side_calculator import SideCalculatorDialog
from mainwindow import appearance_dialog, mainwindow
from mainwindow.appearance_dialog import Appearance, AppearanceDialog
from mainwindow.mainwindow import Mainwindow

SRC = Path(__file__).resolve().parents[1] / "src"
QT_OBJECTS = (QtWidgets.QWidget, QtWidgets.QLayout, QtGui.QAction)
USED = re.compile(r"self\.([A-Za-z_]\w*)")
ASSIGNED = re.compile(r"self\.([A-Za-z_]\w*)\s*(?::[^=\n]+)?=(?!=)")
CASES = {
    "mainwindow": (Mainwindow, mainwindow.UI_FILE),
    "appearance_dialog": (AppearanceDialog, appearance_dialog.UI_FILE),
    "history_lock": (HistoryLock, history_lock.UI_FILE),
    "side_calculator": (SideCalculatorDialog, side_calculator.UI_FILE),
}
APPEARANCE = Appearance("Arial", 12, "#000000")


def ui_objects(ui_file):
    """Objektname und Klasse aller Widgets, Layouts und Aktionen der .ui-Datei."""
    root = ET.parse(ui_file).getroot()
    objects = {
        node.get("name"): node.get("class")
        for tag in ("widget", "layout")
        for node in root.iter(tag)
    }
    objects.update({node.get("name"): "QAction" for node in root.iter("action")})
    return objects


def own_sources(cls):
    """Quelltext der Klasse und ihrer Teile aus src (Mixins, Basisklasse)."""
    files = {getattr(sys.modules[part.__module__], "__file__", None) for part in cls.__mro__}
    return [
        Path(file).read_text(encoding="utf-8")
        for file in sorted(name for name in files if name)
        if Path(file).resolve().is_relative_to(SRC.resolve())
    ]


def widget_hints(cls):
    """Annotierte Attribute, deren Typ ein Qt-Widget, -Layout oder eine Aktion ist."""
    return {
        name: hint
        for name, hint in typing.get_type_hints(cls).items()
        if inspect.isclass(hint) and issubclass(hint, QT_OBJECTS)
    }


@pytest.mark.parametrize("case", CASES)
def test_widgets_used_in_code_are_annotated(case):
    cls, ui_file = CASES[case]
    objects = ui_objects(ui_file)
    used = {name for source in own_sources(cls) for name in USED.findall(source)}

    missing = sorted((used & objects.keys()) - widget_hints(cls).keys())

    assert missing == []


@pytest.mark.parametrize("case", CASES)
def test_annotated_widgets_exist_in_ui_with_that_class(case):
    cls, ui_file = CASES[case]
    objects = ui_objects(ui_file)
    assigned = {name for source in own_sources(cls) for name in ASSIGNED.findall(source)}
    from_ui = {name: hint for name, hint in widget_hints(cls).items() if name not in assigned}

    assert from_ui
    wrong = {
        name: (objects.get(name), hint.__name__)
        for name, hint in from_ui.items()
        if objects.get(name) != hint.__name__
    }
    assert wrong == {}


@pytest.fixture
def created(make_window, tmp_path, monkeypatch):
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "daten"))
    factories = {
        "mainwindow": make_window,
        "appearance_dialog": lambda: AppearanceDialog(APPEARANCE, APPEARANCE),
        "history_lock": lambda: HistoryLock(tmp_path / "liste.db"),
        "side_calculator": SideCalculatorDialog,
    }
    made = []

    def make(case):
        made.append(factories[case]())
        return made[-1]

    yield make
    for widget in made:
        if not isinstance(widget, Mainwindow):
            widget.deleteLater()


@pytest.mark.parametrize("case", CASES)
def test_loaded_widgets_have_the_annotated_type(case, created):
    cls, ui_file = CASES[case]
    instance = created(case)
    objects = ui_objects(ui_file)

    for name, hint in widget_hints(cls).items():
        if name in objects:
            assert isinstance(getattr(instance, name), hint), name
