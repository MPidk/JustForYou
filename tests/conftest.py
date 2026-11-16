import os
import sqlite3

import pytest
from PyQt6.QtCore import QEvent, QSettings
from PyQt6.QtWidgets import QApplication

from database.storage import DATA_DIR_ENV
from mainwindow import mainwindow
from mainwindow.mainwindow import Mainwindow

SCHEMA = """
CREATE TABLE REF_BRANCHES (ID INTEGER NOT NULL PRIMARY KEY, BRANCH TEXT NOT NULL);
CREATE TABLE CALCULATIONS (
    ID INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    CALCULATION TEXT NOT NULL,
    CREATED_ON ANY DEFAULT (current_timestamp) NOT NULL,
    BRANCH_ID INTEGER NOT NULL,
    RESULT TEXT NOT NULL
);
"""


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

    def make(modules=None):
        connection = sqlite3.connect(":memory:")
        connection.executescript(SCHEMA)
        created.append(Mainwindow(connection, modules))
        return created[-1]

    yield make
    for window in created:
        window.close()
        window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


@pytest.fixture
def window(make_window):
    return make_window()
