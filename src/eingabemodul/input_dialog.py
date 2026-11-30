"""
Eingabemodul als eigenes Fenster: dünne Hülle um ``InputPanel``.

Das Hauptfenster bettet ``InputPanel`` direkt ein. ``InputDialog``,
``ask_values`` und ``zahl_abfragen`` (Klassendiagramm: Eingabemodul.zahlAbfragen)
bleiben für Aufrufer, die modal nach Werten fragen wollen.
"""

from collections.abc import Sequence
from decimal import Decimal

from PyQt6 import QtWidgets

from eingabemodul.input_panel import InputPanel, SideCallback
from eingabemodul.input_values import format_value, list_entries, parameter_title, parse_number
from eingabemodul.widgets import DIALOG_STYLE
from grundrechner.mod_calcbase import (
    BranchFunction,
    FunctionResult,
    ParameterDef,
    format_number,
)

__all__ = [
    "InputDialog",
    "InputPanel",
    "SideCallback",
    "ask_values",
    "format_value",
    "list_entries",
    "parameter_title",
    "parse_number",
    "zahl_abfragen",
]
DIALOG_MIN_WIDTH = 420
DIALOG_MARGIN = 10


class InputDialog(QtWidgets.QDialog):
    """
    Eingabemodul in einem eigenen Fenster.

    Das Fenster enthält nur ein ``InputPanel`` (``panel``): „Fertig“ bzw. der
    letzte Wert schließt mit Accepted, „Abbrechen“ und Esc mit Rejected.
    """

    def __init__(
        self,
        function: BranchFunction,
        parent: QtWidgets.QWidget | None = None,
        on_side_calculation: SideCallback | None = None,
    ) -> None:
        """Dialog mit den Eingabefeldern einer Branchenfunktion aufbauen."""
        super().__init__(parent)
        self.function = function
        self.setObjectName("dlg_input")
        self.setWindowTitle(function.title)
        self.setStyleSheet(DIALOG_STYLE)
        self.setMinimumWidth(DIALOG_MIN_WIDTH)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(DIALOG_MARGIN, DIALOG_MARGIN, DIALOG_MARGIN, DIALOG_MARGIN)
        self.panel = InputPanel(self)
        self.panel.show_description = True
        self.panel.lbl_title.hide()
        self.panel.finished.connect(self._finished)
        self.panel.cancelled.connect(self.reject)
        layout.addWidget(self.panel)
        self.panel.start(function, on_side_calculation)

    def values(self) -> list[Decimal]:
        """Die bisher gültig eingegebenen Werte, nach dem Abschluss alle."""
        return self.panel.values()

    def current_parameter(self) -> ParameterDef | None:
        """Der gerade abgefragte Parameter (siehe ``InputPanel``)."""
        return self.panel.current_parameter()

    def type_text(self, text: str) -> None:
        """Text wie getippt ins Eingabefeld schreiben."""
        self.panel.type_text(text)

    def confirm(self) -> bool:
        """„Weiter“: Wert prüfen und übernehmen."""
        return self.panel.confirm()

    def choose(self, index: int) -> bool:
        """Auswahl Nummer ``index`` übernehmen."""
        return self.panel.choose(index)

    def finish(self) -> bool:
        """„Fertig“ bei Funktionen mit beliebig vielen Werten."""
        return self.panel.finish()

    def _finished(self, _values: list[Decimal]) -> None:
        """Dialog schließen, sobald alle Eingaben fertig sind."""
        self.accept()


def ask_values(
    function: BranchFunction,
    parent: QtWidgets.QWidget | None = None,
    on_side_calculation: SideCallback | None = None,
) -> list[Decimal] | None:
    """Fragt alle Parameter von ``function`` ab; None, wenn der Benutzer abbricht (/T80/)."""
    dialog = InputDialog(function, parent, on_side_calculation)
    try:
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            return dialog.values()
        return None
    finally:
        dialog.deleteLater()


def _single_value(values: Sequence[Decimal]) -> FunctionResult:
    """Einzelnen Wert ohne Rechnung als Ergebnis zurückgeben."""
    return FunctionResult(task="", result=format_number(values[0]), value=values[0])


def zahl_abfragen(
    parameter: ParameterDef,
    parent: QtWidgets.QWidget | None = None,
    on_side_calculation: SideCallback | None = None,
) -> Decimal | None:
    """Fragt genau einen Parameter ab (Klassendiagramm: Eingabemodul.zahlAbfragen)."""
    function = BranchFunction(
        key="zahl_abfragen",
        title=f"{parameter.name} eingeben",
        description="",
        help_text="Wert eingeben und mit „Weiter“ bestätigen.",
        parameters=(parameter,),
        compute=_single_value,
    )
    values = ask_values(function, parent, on_side_calculation)
    return None if values is None else values[0]
