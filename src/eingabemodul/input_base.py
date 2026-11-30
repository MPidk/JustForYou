"""
Gemeinsame Grundlage der Teile des Eingabefelds.

``InputPanel`` setzt sich aus ``InputLayoutMixin`` (Aufbau und Größe) und
``InputKeysMixin`` (Tastatureingabe) zusammen; den Ablauf der Abfrage regelt
``InputPanel`` selbst. Hier steht der Zustand, den die Teile gemeinsam nutzen.
"""

from decimal import Decimal

from PyQt6 import QtCore, QtWidgets

from grundrechner.mod_calcbase import BranchFunction, ParameterDef


class PanelBase(QtWidgets.QWidget):
    """
    Gemeinsamer Zustand und Vertrag von Aufbau, Tastatureingabe und Ablauf.

    Die Methoden unten ruft ein Teil beim anderen auf; hier stehen sie mit Typ, damit
    der Vertrag zwischen den Teilen sichtbar ist und mypy ihn prüft.
    """

    function: BranchFunction | None
    key_size: tuple[int, int] | None
    le_value: QtWidgets.QLineEdit
    lbl_error: QtWidgets.QLabel
    frm_keypad: QtWidgets.QWidget
    frm_select: QtWidgets.QWidget
    lbl_search: QtWidgets.QLabel
    cmb_choice: QtWidgets.QComboBox
    btn_choice_ok: QtWidgets.QPushButton
    _active: bool
    _values: list[Decimal]
    _parameter: ParameterDef | None
    _actions_pinned: bool
    _restyle_timer: QtCore.QTimer

    def current_parameter(self) -> ParameterDef | None:
        """Der gerade abgefragte Parameter. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def accepts_numbers(self) -> bool:
        """True, wenn gerade eine Zahl gefragt ist. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def _list_mode(self) -> bool:
        """True, wenn mehrere Werte als Liste erlaubt sind. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def _blocked(self, what: str) -> None:
        """Hinweis, dass eine Taste gerade gesperrt ist. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def confirm(self) -> bool:
        """„Weiter“: Wert prüfen und übernehmen. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def finish(self) -> bool:
        """„Fertig“ bei beliebig vielen Werten. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def cancel(self) -> None:
        """Eingabe abbrechen. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def choose_selected(self) -> bool:
        """Eintrag der Auswahlliste übernehmen. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def type_search(self, text: str) -> None:
        """Zeichen in die Auswahlliste tippen. Umgesetzt in ``InputSelectMixin``."""
        raise NotImplementedError

    def clear_input(self) -> None:
        """Eingabefeld leeren. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def show_help(self) -> None:
        """Hilfetext zeigen. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def open_side_calculation(self) -> None:
        """Nebenrechnung öffnen. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def _back_clicked(self) -> None:
        """„Zurück“ zur vorigen Eingabe. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def _entry_clicked(self, item: QtWidgets.QListWidgetItem) -> None:
        """Bisherige Eingabe zum Ändern öffnen. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def _update_done(self) -> None:
        """„Fertig“ je nach Stand freigeben. Umgesetzt in ``InputPanel``."""
        raise NotImplementedError

    def _type(self, char: str) -> None:
        """Zeichen wie getippt einfügen. Umgesetzt in ``InputKeysMixin``."""
        raise NotImplementedError

    def _comma_key(self) -> None:
        """Komma- bzw. Trennertaste. Umgesetzt in ``InputKeysMixin``."""
        raise NotImplementedError

    def _toggle_sign(self) -> None:
        """Vorzeichen wechseln. Umgesetzt in ``InputKeysMixin``."""
        raise NotImplementedError
