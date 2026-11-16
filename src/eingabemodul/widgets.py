"""Gemeinsame Bausteine für die Dialoge des Eingabemoduls."""

from PyQt6 import QtCore, QtWidgets

KEY_MIN_WIDTH = 64
KEY_MIN_HEIGHT = 52
BUTTON_MIN_HEIGHT = 44
FIELD_MIN_HEIGHT = 48
DIALOG_STYLE = (
    'QLineEdit[state="error"] { border: 2px solid #FF453A; }\n'
    "QPushButton:disabled { color: rgba(128, 128, 128, 170); background: transparent;"
    " border: 2px dashed rgba(128, 128, 128, 130); }"
)


def set_state(widget: QtWidgets.QWidget, state: str) -> None:
    """Setzt die Stylesheet-Eigenschaft ``state`` und zeichnet das Widget neu."""
    widget.setProperty("state", state)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def make_label(name: str, text: str = "", role: str = "") -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    if role:
        label.setProperty("role", role)
    return label


def make_key(name: str, text: str, role: str, tooltip: str = "") -> QtWidgets.QPushButton:
    """
    Taste der Bildschirmtastatur.

    Tasten nehmen keinen Fokus an, damit das Eingabefeld ihn behält und
    die physische Tastatur nach einem Klick weiter dort schreibt.
    """
    button = QtWidgets.QPushButton(text)
    button.setObjectName(name)
    button.setProperty("role", role)
    button.setMinimumSize(KEY_MIN_WIDTH, KEY_MIN_HEIGHT)
    expanding = QtWidgets.QSizePolicy.Policy.Expanding
    button.setSizePolicy(expanding, expanding)
    button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    button.setAutoDefault(False)
    if tooltip:
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
    return button


def make_button(name: str, text: str, role: str = "", tooltip: str = "") -> QtWidgets.QPushButton:
    """Schaltfläche unterhalb der Tastatur, ausreichend groß für Touch und Sehschwäche."""
    button = QtWidgets.QPushButton(text)
    button.setObjectName(name)
    if role:
        button.setProperty("role", role)
    button.setMinimumHeight(BUTTON_MIN_HEIGHT)
    if tooltip:
        button.setToolTip(tooltip)
    return button
