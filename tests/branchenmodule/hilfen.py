"""Kurzformen für die Tests der Branchenmodule."""

from decimal import Decimal

from grundrechner.mod_calcbase import FunctionResult, ParameterDef, to_decimal


def rechne(modul, key, *werte, modus=None) -> FunctionResult:
    """Funktion ``key`` des Moduls mit den Eingaben ``werte`` ausführen."""
    funktion = modul.branch_module().function(key, modus)
    return funktion.run([to_decimal(wert) for wert in werte])


def parameter(modul, key, index, *bisher, modus=None) -> ParameterDef:
    """Parameter Nummer ``index`` nach den bisherigen Eingaben ``bisher``."""
    funktion = modul.branch_module().function(key, modus)
    return funktion.parameter(index, [to_decimal(wert) for wert in bisher])


def einzelwerte(ergebnis: FunctionResult) -> dict[str, Decimal | None]:
    """Die Einzelwerte eines Ergebnisses als {Beschriftung: Zahlenwert}."""
    return {item.label: item.value for item in ergebnis.items}
