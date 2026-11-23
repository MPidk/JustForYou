"""Vertrag der Teile von Hauptfenster und Eingabefeld (docs/architektur.md)."""

import ast
import sys
from pathlib import Path


def declared_contract(base):
    """Methoden, die eine Basisklasse nur als Vertrag deklariert (Rumpf wirft einen Fehler)."""
    tree = ast.parse(Path(sys.modules[base.__module__].__file__).read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == base.__name__)
    return [
        item.name
        for item in cls.body
        if isinstance(item, ast.FunctionDef)
        and any(isinstance(node, ast.Raise) for node in ast.walk(item))
    ]


def test_mainwindow_parts_fulfil_their_contract():
    from mainwindow.base import MainwindowBase
    from mainwindow.mainwindow import Mainwindow

    names = declared_contract(MainwindowBase)
    assert names
    for name in names:
        assert getattr(Mainwindow, name) is not getattr(MainwindowBase, name), name


def test_input_panel_parts_fulfil_their_contract():
    from eingabemodul.input_base import PanelBase
    from eingabemodul.input_panel import InputPanel

    names = declared_contract(PanelBase)
    assert names
    for name in names:
        assert getattr(InputPanel, name) is not getattr(PanelBase, name), name
