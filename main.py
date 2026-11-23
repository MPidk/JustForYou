"""Startpunkt von JustForYou: Module laden, Hauptfenster öffnen, --register-modules."""

import sys

from PyQt6 import QtCore, QtWidgets

from modulregister.registry import (
    STATUS_ACTIVE,
    ModuleSelectionError,
    load_branch_modules,
    register_modules,
)

REGISTER_FLAG = "--register-modules"
QT_TRANSLATION = "qtbase_de"


def register() -> int:
    """Prüft die gewählten Module und protokolliert sie; 0 nur, wenn alle aktiv sind."""
    try:
        statuses = register_modules()
    except ModuleSelectionError as error:
        print(f"Ungültige Modulauswahl: {error}")
        return 2
    for key, status in statuses.items():
        print(f"{key}: {status}")
    return 0 if all(status == STATUS_ACTIVE for status in statuses.values()) else 1


def install_german(app: QtWidgets.QApplication) -> QtCore.QTranslator | None:
    """
    Deutsche Texte für alles, was Qt selbst beschriftet.

    Betrifft OK/Abbrechen, Ja/Nein und die Kontextmenüs der Eingabefelder.
    None, wenn die Übersetzung fehlt.
    """
    translator = QtCore.QTranslator(app)
    folder = QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)
    if not translator.load(QT_TRANSLATION, folder):
        return None
    app.installTranslator(translator)
    return translator


def main():
    """Programmstart; mit --register-modules nur die Module prüfen."""
    if REGISTER_FLAG in sys.argv[1:]:
        sys.exit(register())

    app = QtWidgets.QApplication(sys.argv)
    install_german(app)

    try:
        modules = load_branch_modules()
    except ModuleSelectionError as error:
        QtWidgets.QMessageBox.critical(None, "JustForYou", f"Ungültige Modulauswahl:\n{error}")
        sys.exit(2)

    from mainwindow.mainwindow import Mainwindow

    window = Mainwindow(None, modules)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
