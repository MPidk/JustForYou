import os
import sqlite3

import pytest
from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication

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
def window(app):
    connection = sqlite3.connect(":memory:")
    connection.executescript(SCHEMA)
    created = Mainwindow(connection)
    yield created
    created.close()
    created.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
