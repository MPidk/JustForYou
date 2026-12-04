"""
Startpunkt von JustForYou: Lieferung lesen, Module laden, Hauptfenster öffnen.

Mit ``--register-modules`` werden nur die Module geprüft und protokolliert.
Gibt es eine Lieferkonfiguration (``lieferung.json``), bestimmt sie Module,
Farbschemata und das Passwort; sonst gilt die bisherige Auswahl.
"""

import sys
from collections.abc import Sequence

from PyQt6 import QtCore, QtWidgets

from auslieferung.delivery import Delivery, DeliveryError, load_delivery
from modulregister.registry import (
    STATUS_ACTIVE,
    ModuleSelectionError,
    ModuleSpec,
    failure_message,
    load_modules,
    register_modules,
)

REGISTER_FLAG = "--register-modules"
QT_TRANSLATION = "qtbase_de"
WINDOWS_APP_ID = "KWD.JustForYou"


def use_own_taskbar_entry() -> None:
    """Unter Windows einen eigenen Taskleisten-Eintrag anmelden."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)


def delivered_modules(delivery: Delivery | None) -> tuple[str, ...] | None:
    """Module der Lieferung; None ohne Lieferung (dann gilt die bisherige Auswahl)."""
    return None if delivery is None else delivery.modules


def register() -> int:
    """Prüft die gewählten Module und protokolliert sie; 0 nur, wenn alle aktiv sind."""
    try:
        delivery = load_delivery()
        statuses = register_modules(selection=delivered_modules(delivery))
    except DeliveryError as error:
        print(f"Ungültige Lieferkonfiguration: {error}")
        return 2
    except ModuleSelectionError as error:
        print(f"Ungültige Modulauswahl: {error}")
        return 2
    for key, status in statuses.items():
        print(f"{key}: {status}")
    return 0 if all(status == STATUS_ACTIVE for status in statuses.values()) else 1


def install_german(app: QtWidgets.QApplication) -> QtCore.QTranslator | None:
    """Deutsche Texte für alles, was Qt selbst beschriftet; None, wenn die Übersetzung fehlt."""
    translator = QtCore.QTranslator(app)
    folder = QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)
    if not translator.load(QT_TRANSLATION, folder):
        return None
    app.installTranslator(translator)
    return translator


def report_failed_modules(
    parent: QtWidgets.QWidget | None, failed: Sequence[tuple[ModuleSpec, str]]
) -> bool:
    """Hinweisfenster, wenn gewählte Module fehlen oder fehlerhaft sind."""
    message = failure_message(failed)
    if not message:
        return False
    QtWidgets.QMessageBox.warning(parent, "JustForYou", message)
    return True


def main():
    """Programmstart; mit --register-modules nur die Module prüfen."""
    if REGISTER_FLAG in sys.argv[1:]:
        sys.exit(register())

    use_own_taskbar_entry()
    app = QtWidgets.QApplication(sys.argv)
    install_german(app)

    from mainwindow.theme import app_icon

    app.setWindowIcon(app_icon())

    try:
        delivery = load_delivery()
    except DeliveryError as error:
        QtWidgets.QMessageBox.critical(
            None, "JustForYou", f"Ungültige Lieferkonfiguration:\n{error}"
        )
        sys.exit(2)
    try:
        loaded = load_modules(delivered_modules(delivery))
    except ModuleSelectionError as error:
        QtWidgets.QMessageBox.critical(None, "JustForYou", f"Ungültige Modulauswahl:\n{error}")
        sys.exit(2)

    from mainwindow.mainwindow import Mainwindow

    if delivery is None:
        window = Mainwindow(None, loaded.modules)
    else:
        window = Mainwindow(
            None, loaded.modules, delivery.color_schemes(), delivery.password
        )
    window.show()
    report_failed_modules(window, loaded.failed)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
