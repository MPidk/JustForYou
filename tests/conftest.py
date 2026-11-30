import os
import sqlite3
from pathlib import Path

import pytest
from PyQt6.QtCore import QEvent, QSettings
from PyQt6.QtWidgets import QApplication

from database.storage import DATA_DIR_ENV, SCHEMA
from mainwindow import mainwindow
from mainwindow.mainwindow import Mainwindow

EXISTING_BRANCHES = (
    (1, "Grundrechner"),
    (2, "Finanzrechner"),
    (3, "Notenrechner"),
    (4, "Prozentrechner"),
    (5, "Kreditrechner"),
    (6, "IT-Rechner"),
    (7, "Mathe-Rechner"),
)
WINDOWS_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
if WINDOWS_FONTS.is_dir():
    os.environ.setdefault("QT_QPA_FONTDIR", str(WINDOWS_FONTS))


@pytest.fixture(scope="session")
def app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_window(app, tmp_path, monkeypatch):
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "daten"))
    settings_file = str(tmp_path / "settings.ini")

    def isolated_settings(*_names):
        return QSettings(settings_file, QSettings.Format.IniFormat)

    monkeypatch.setattr(mainwindow, "QSettings", isolated_settings)
    created = []

    def make(modules=None, locked=False, schemes=None, password=None):
        connection = None
        if not locked:
            connection = sqlite3.connect(":memory:")
            connection.executescript(SCHEMA)
            connection.executemany(
                "INSERT INTO REF_BRANCHES (ID, BRANCH) VALUES (?, ?);", EXISTING_BRANCHES
            )
        created.append(Mainwindow(connection, modules, schemes, password))
        return created[-1]

    yield make
    for window in created:
        window.close()
        window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


@pytest.fixture
def window(make_window):
    return make_window()
