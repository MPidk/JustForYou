"""Branchenmodul Prozentrechnung (/F200/–/F250/), Referenz für alle weiteren Module."""

from collections.abc import Sequence
from decimal import Decimal

from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    CalculationError,
    FunctionResult,
    ParameterDef,
    ResultItem,
    format_euro,
    format_number,
    is_representable,
    round_cents,
    round_significant,
)

HUNDRED = Decimal(100)

GRUNDWERT = ParameterDef("Grundwert", minimum=0)
GRUNDWERT_POSITIV = ParameterDef("Grundwert", minimum=0, minimum_exclusive=True)
PROZENTSATZ = ParameterDef("Prozentsatz", unit="%", minimum=0)
PROZENTSATZ_HOECHSTENS_100 = ParameterDef("Prozentsatz", unit="%", minimum=0, maximum=100)
PROZENTWERT = ParameterDef("Prozentwert", minimum=0)
NETTOPREIS = ParameterDef("Nettopreis", unit="€", minimum=0)
BRUTTOPREIS = ParameterDef("Bruttopreis", unit="€", minimum=0)
MWST_SATZ = ParameterDef("MwSt-Satz", unit="%", minimum=0)


def _finite(value: Decimal) -> Decimal:
    """Wert zurückgeben; Fehler, wenn er zu groß zum Darstellen ist."""
    if not is_representable(value):
        raise CalculationError("Das Ergebnis ist zu groß und kann nicht dargestellt werden.")
    return value


def _rounded(value: Decimal) -> Decimal:
    """Auf gültige Stellen runden und die Größe prüfen."""
    return round_significant(_finite(value))


def _base_task(title: str, values: Sequence[Decimal]) -> str:
    """Aufgabentext mit Grundwert und Prozentsatz."""
    return (
        f"{title}: Grundwert {format_number(values[0])}, "
        f"Prozentsatz {format_number(values[1])} %"
    )


def _number(label: str, value: Decimal, unit: str = "") -> ResultItem:
    """Ergebniszeile mit Zahl und optionaler Einheit."""
    return ResultItem(label, format_number(value) + (f" {unit}" if unit else ""), value)


def _changed_base(
    title: str, label: str, values: Sequence[Decimal], sign: int
) -> FunctionResult:
    """Grundwert um den Prozentsatz vermehren oder vermindern."""
    base, rate = values
    part = _rounded(base * rate / HUNDRED)
    result = _rounded(base + sign * base * rate / HUNDRED)
    return FunctionResult(
        _base_task(title, values),
        format_number(result),
        result,
        items=(_number(label, result), _number("Prozentwert", part)),
    )


def _prozent_dazu(values: Sequence[Decimal]) -> FunctionResult:
    """Grundwert um den Prozentsatz erhöhen."""
    return _changed_base("% dazu", "Vermehrter Grundwert", values, 1)


def _prozent_weg(values: Sequence[Decimal]) -> FunctionResult:
    """Grundwert um den Prozentsatz verringern."""
    return _changed_base("% weg", "Verminderter Grundwert", values, -1)


def _prozent_davon(values: Sequence[Decimal]) -> FunctionResult:
    """Prozentwert aus Grundwert und Prozentsatz berechnen."""
    base, rate = values
    result = _rounded(base * rate / HUNDRED)
    return FunctionResult(
        _base_task("% davon", values),
        format_number(result),
        result,
        items=(_number("Prozentwert", result),),
    )


def _prozent_satz(values: Sequence[Decimal]) -> FunctionResult:
    """Prozentsatz aus Grundwert und Prozentwert berechnen."""
    base, part = values
    result = _rounded(part / base * HUNDRED)
    task = f"% Satz: Grundwert {format_number(base)}, Prozentwert {format_number(part)}"
    return FunctionResult(
        task, f"{format_number(result)} %", result, items=(_number("Prozentsatz", result, "%"),)
    )


def _vat_result(
    title: str,
    given: str,
    wanted: str,
    values: Sequence[Decimal],
    price: Decimal,
    tax: Decimal,
) -> FunctionResult:
    """Ergebnis mit gesuchtem Preis und Mehrwertsteuer zusammenstellen."""
    return FunctionResult(
        f"{title}: {given} {format_number(values[0])} €, MwSt-Satz {format_number(values[1])} %",
        f"{format_euro(price)}; MwSt {format_euro(tax)}",
        price,
        items=(
            ResultItem(wanted, format_euro(price), price),
            ResultItem("MwSt", format_euro(tax), tax),
        ),
    )


def _brutto_aus_netto(values: Sequence[Decimal]) -> FunctionResult:
    """Bruttopreis und Mehrwertsteuer aus dem Nettopreis berechnen."""
    net, rate = values
    tax = round_cents(_finite(net * rate / HUNDRED))
    gross = round_cents(_finite(net + tax))
    return _vat_result("Brutto aus Netto", "Nettopreis", "Bruttopreis", values, gross, tax)


def _netto_aus_brutto(values: Sequence[Decimal]) -> FunctionResult:
    """Nettopreis und Mehrwertsteuer aus dem Bruttopreis berechnen."""
    gross, rate = values
    net = round_cents(_finite(gross / (1 + rate / HUNDRED)))
    tax = round_cents(gross - net)
    return _vat_result("Netto aus Brutto", "Bruttopreis", "Nettopreis", values, net, tax)


FUNCTIONS = (
    BranchFunction(
        key="prozent_dazu",
        title="% dazu",
        description="Grundwert um einen Prozentsatz erhöhen",
        help_text=(
            "Berechnet den vermehrten Grundwert, z. B. einen Preis nach einem Aufschlag. "
            "Zuerst wird der Prozentwert bestimmt: Grundwert mal Prozentsatz geteilt durch 100. "
            "Dieser Prozentwert wird zum Grundwert addiert. "
            "Beispiel: 200 plus 19 % ergibt 200 + 38 = 238."
        ),
        parameters=(GRUNDWERT, PROZENTSATZ),
        compute=_prozent_dazu,
        example=((200, 19), 238),
    ),
    BranchFunction(
        key="prozent_weg",
        title="% weg",
        description="Grundwert um einen Prozentsatz vermindern",
        help_text=(
            "Berechnet den verminderten Grundwert, z. B. einen Preis nach Rabatt. "
            "Der Prozentwert ist Grundwert mal Prozentsatz geteilt durch 100 und wird vom "
            "Grundwert abgezogen. Der Prozentsatz darf höchstens 100 % betragen. "
            "Beispiel: 200 minus 15 % ergibt 200 − 30 = 170."
        ),
        parameters=(GRUNDWERT, PROZENTSATZ_HOECHSTENS_100),
        compute=_prozent_weg,
        example=((200, 15), 170),
    ),
    BranchFunction(
        key="prozent_davon",
        title="% davon",
        description="Prozentwert vom Grundwert berechnen",
        help_text=(
            "Berechnet den Prozentwert, also den Anteil am Grundwert. "
            "Prozentwert gleich Grundwert mal Prozentsatz geteilt durch 100. "
            "Beispiel: 12 % von 250 sind 250 · 12 / 100 = 30."
        ),
        parameters=(GRUNDWERT, PROZENTSATZ),
        compute=_prozent_davon,
        example=((Decimal("526.55"), 19), Decimal("100.045")),
    ),
    BranchFunction(
        key="prozent_satz",
        title="% Satz",
        description="Prozentsatz aus Grundwert und Prozentwert",
        help_text=(
            "Berechnet, wie viel Prozent der Prozentwert vom Grundwert ausmacht. "
            "Prozentsatz gleich Prozentwert geteilt durch Grundwert mal 100. "
            "Der Grundwert muss größer als 0 sein, weil durch ihn geteilt wird. "
            "Beispiel: 20 von 80 sind 20 / 80 · 100 = 25 %."
        ),
        parameters=(GRUNDWERT_POSITIV, PROZENTWERT),
        compute=_prozent_satz,
        example=((80, 20), 25),
    ),
    BranchFunction(
        key="brutto_aus_netto",
        title="Brutto aus Netto",
        description="Bruttopreis und MwSt aus dem Nettopreis",
        help_text=(
            "Berechnet den Bruttopreis aus Nettopreis und Mehrwertsteuersatz. "
            "Die Mehrwertsteuer ist Nettopreis mal MwSt-Satz geteilt durch 100, "
            "auf Cent gerundet. Der Bruttopreis ist Nettopreis plus Mehrwertsteuer. "
            "Beispiel: 100,00 € netto mit 19 % ergeben 19,00 € MwSt und 119,00 € brutto."
        ),
        parameters=(NETTOPREIS, MWST_SATZ),
        compute=_brutto_aus_netto,
        example=((100, 19), 119),
    ),
    BranchFunction(
        key="netto_aus_brutto",
        title="Netto aus Brutto",
        description="Nettopreis und MwSt aus dem Bruttopreis",
        help_text=(
            "Berechnet den Nettopreis aus Bruttopreis und Mehrwertsteuersatz. "
            "Der Nettopreis ist Bruttopreis geteilt durch (1 plus MwSt-Satz durch 100), "
            "auf Cent gerundet. Die Mehrwertsteuer ist Bruttopreis minus Nettopreis. "
            "Beispiel: 119,00 € brutto mit 19 % ergeben 100,00 € netto und 19,00 € MwSt."
        ),
        parameters=(BRUTTOPREIS, MWST_SATZ),
        compute=_netto_aus_brutto,
        example=((119, 19), 100),
    ),
)


class PercentModule(BranchModule):
    """Prozentrechnung mit sechs Funktionen."""

    key = "mod_percent"
    title = "Prozentrechnung"
    history_name = "Prozentrechner"
    order = 10

    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls (Kap. 9.2)."""
        return FUNCTIONS


def branch_module() -> BranchModule:
    """Einstieg für das Modulregister: liefert ein ``PercentModule``."""
    return PercentModule()
