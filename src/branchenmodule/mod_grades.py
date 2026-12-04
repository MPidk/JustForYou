"""Branchenmodul Schule: Notenauswertung mit Noten 1–6 oder Notenpunkten 0–15 (/F500/)."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    FunctionResult,
    ParameterDef,
    ResultItem,
    format_cents,
)

MODE_GRADES = "Noten 1–6"
MODE_POINTS = "Punkte 0–15"
GRADE_FOR_POINTS = (
    "6", "5-", "5", "5+", "4-", "4", "4+", "3-", "3", "3+", "2-", "2", "2+", "1-", "1", "1+",
)

NOTE = ParameterDef("Note", minimum=1, maximum=6, integer=True)
NOTENPUNKTE = ParameterDef("Notenpunkte", minimum=0, maximum=15, integer=True)


def _evaluate(values: Sequence[Decimal]) -> tuple[Decimal, int]:
    """Durchschnitt (2 Nachkommastellen) und kaufmännisch gerundete Empfehlung."""
    total = Decimal(sum(int(value) for value in values))
    average = total / Decimal(len(values))
    rounded = average.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    recommendation = int(average.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return rounded, recommendation


def _list_text(values: Sequence[Decimal]) -> str:
    """Eingegebene Werte als Text, getrennt durch Semikolon."""
    return "; ".join(str(int(value)) for value in values)


def _summary_items(
    values: Sequence[Decimal], average: Decimal, recommendation: str, recommended: int
) -> tuple[ResultItem, ...]:
    """Ergebniszeilen Anzahl, Durchschnitt und Empfehlung."""
    return (
        ResultItem("Anzahl", str(len(values)), Decimal(len(values))),
        ResultItem("Durchschnitt", format_cents(average), average),
        ResultItem("Empfehlung", recommendation, Decimal(recommended)),
    )


def _grades(values: Sequence[Decimal]) -> FunctionResult:
    """Noten auswerten: Anzahl, Durchschnitt und empfohlene Note."""
    average, recommendation = _evaluate(values)
    return FunctionResult(
        f"Notenauswertung (Noten): {_list_text(values)}",
        f"Anzahl {len(values)}; Durchschnitt {format_cents(average)}; "
        f"Empfehlung {recommendation}",
        average,
        items=_summary_items(values, average, str(recommendation), recommendation),
    )


def _points(values: Sequence[Decimal]) -> FunctionResult:
    """Punkte auswerten: Anzahl, Durchschnitt, empfohlene Punktzahl und Note."""
    average, recommendation = _evaluate(values)
    grade = GRADE_FOR_POINTS[recommendation]
    return FunctionResult(
        f"Notenauswertung (Punkte): {_list_text(values)}",
        f"Anzahl {len(values)}; Durchschnitt {format_cents(average)}; "
        f"Empfehlung {recommendation} Punkte (Note {grade})",
        average,
        items=(
            *_summary_items(values, average, f"{recommendation} Punkte", recommendation),
            ResultItem("Note", grade, None),
        ),
    )


GRADES_FUNCTION = BranchFunction(
    key="notenauswertung",
    title="Notenauswertung",
    description="Anzahl, Durchschnitt und Zeugnisnote aus Noten 1–6",
    help_text=(
        "Die Noten werden nacheinander eingegeben, mit „Fertig“ wird ausgewertet. "
        "Alternativ lassen sich alle Noten auf einmal als Liste eingeben, durch Kommas "
        "getrennt, z. B. „1, 2, 2, 3“. "
        "Der Durchschnitt ist die Summe aller Noten geteilt durch ihre Anzahl, angezeigt "
        "mit zwei Nachkommastellen. Die Empfehlung für die Zeugnisnote ist der "
        "Durchschnitt kaufmännisch auf eine ganze Note gerundet (ab 0,5 wird aufgerundet)."
    ),
    parameters=(NOTE,),
    compute=_grades,
    example=((1, 2, 2, 3), 2),
    repeat_last=True,
    list_input=True,
)

POINTS_FUNCTION = BranchFunction(
    key="notenauswertung",
    title="Notenauswertung",
    description="Anzahl, Durchschnitt und Zeugnisnote aus Notenpunkten 0–15",
    help_text=(
        "Die Notenpunkte werden nacheinander eingegeben, mit „Fertig“ wird ausgewertet. "
        "Alternativ lassen sich alle Punkte auf einmal als Liste eingeben, durch Kommas "
        "getrennt, z. B. „10, 11, 12“. "
        "Der Durchschnitt ist die Summe aller Punkte geteilt durch ihre Anzahl, angezeigt "
        "mit zwei Nachkommastellen. Die Empfehlung ist der Durchschnitt kaufmännisch auf "
        "ganze Punkte gerundet (ab 0,5 wird aufgerundet) und zusätzlich als Note mit Tendenz "
        "angegeben, z. B. 11 Punkte = Note 2."
    ),
    parameters=(NOTENPUNKTE,),
    compute=_points,
    example=((10, 11, 12), 11),
    repeat_last=True,
    list_input=True,
)


class GradesModule(BranchModule):
    """Notenauswertung, umschaltbar zwischen Noten und Notenpunkten."""

    key = "mod_grades"
    title = "Schule"
    history_name = "Notenrechner"
    order = 40
    modes = (MODE_GRADES, MODE_POINTS)

    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls (Kap. 9.2)."""
        if mode is None or mode == MODE_GRADES:
            return (GRADES_FUNCTION,)
        if mode == MODE_POINTS:
            return (POINTS_FUNCTION,)
        raise ValueError(f"Unbekannter Modus: {mode}")


def branch_module() -> BranchModule:
    """Einstieg für das Modulregister: liefert ein ``GradesModule``."""
    return GradesModule()
