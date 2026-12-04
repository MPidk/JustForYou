"""
Branchenmodul Kreditberechnung (/F300/–/F320/).

Verfahren nach Entscheidung des Auftraggebers: Annuität mit Monatszins
gleich Jahreszins durch 12, Rate auf Cent gerundet, die Schlussrate
gleicht die Rundung aus.
"""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    FunctionResult,
    ParameterDef,
    ResultItem,
    ValidationError,
    format_euro,
    format_number,
    round_cents,
)

MAX_MONTHS = 1200
MAX_AMOUNT = Decimal("999999999999.99")
MAX_INTEREST = 1000
HALF_CENT = Decimal("0.005")
MONTHS_PER_YEAR = 12
HUNDRED = Decimal(100)
MAX_FINAL_INSTALLMENT = MAX_AMOUNT * 1000

KREDITBETRAG = ParameterDef(
    "Kreditbetrag", unit="€", minimum=0, minimum_exclusive=True, maximum=MAX_AMOUNT
)
ZINSSATZ = ParameterDef("Zinssatz", unit="% p. a.", minimum=0, maximum=MAX_INTEREST)
LAUFZEIT = ParameterDef("Laufzeit", unit="Monate", minimum=1, maximum=MAX_MONTHS, integer=True)
RATE = ParameterDef("Rate", unit="€", minimum=0, minimum_exclusive=True, maximum=MAX_AMOUNT)


def _monthly_rate(interest: Decimal) -> Decimal:
    """Jahreszins in Prozent in den monatlichen Zinsfaktor umrechnen."""
    return interest / HUNDRED / MONTHS_PER_YEAR


def _months_text(months: int) -> str:
    """Laufzeit als Text mit „Monat“ bzw. „Monate“."""
    return "1 Monat" if months == 1 else f"{months} Monate"


def _credit_task(title: str, amount: Decimal, interest: Decimal, last: str) -> str:
    """Aufgabentext eines Kredits mit Betrag, Zinssatz und letzter Angabe."""
    return f"{title}: {format_number(amount)} €, Zinsen {format_number(interest)} %, {last}"


def _installment_plan(
    amount: Decimal, interest: Decimal, months: int
) -> tuple[Decimal, Decimal]:
    """
    Rate (auf Cent) und Schlussrate bei vorgegebener Laufzeit.

    Die genaue Annuität wird auf Cent gerundet. Danach wird der Kredit Monat für
    Monat mit dieser Rate abbezahlt; was im letzten Monat samt Zinsen offen ist,
    wird die Schlussrate.
    """
    if months < 1:
        raise ValidationError("Die Laufzeit muss mindestens 1 Monat betragen.")
    monthly = _monthly_rate(interest)
    rate = round_cents(_exact_annuity(amount, monthly, months))
    remaining = _last_month_balance(amount, monthly, rate, months)
    if not abs(remaining) <= MAX_FINAL_INSTALLMENT:
        raise ValidationError(
            "Bei diesem Zinssatz und dieser Laufzeit wird die Schlussrate zu groß. "
            "Bitte eine kürzere Laufzeit oder einen niedrigeren Zinssatz wählen."
        )
    final = round_cents(remaining)

    if rate <= 0 or final <= 0:
        raise ValidationError(
            "Mit diesen Werten ergibt sich keine sinnvolle Rate in ganzen Cent. "
            "Bitte eine kürzere Laufzeit oder einen höheren Kreditbetrag wählen."
        )
    return rate, final


def _exact_annuity(amount: Decimal, monthly: Decimal, months: int) -> Decimal:
    """Ungerundete Annuität K · q / (1 − (1 + q)^−n); ohne Zinsen einfach K / n."""
    if monthly == 0:
        return amount / months
    discount = 1 - (1 + monthly) ** -months
    return amount * monthly / discount


def _last_month_balance(amount: Decimal, monthly: Decimal, rate: Decimal, months: int) -> Decimal:
    """Offener Betrag samt Zinsen im letzten Monat, wenn vorher ``months − 1`` Raten liefen."""
    growth = 1 + monthly
    balance = amount
    for _ in range(months - 1):
        balance = balance * growth - rate
    return balance * growth


def _term_plan(amount: Decimal, interest: Decimal, rate: Decimal) -> tuple[int, Decimal]:
    """
    Laufzeit in Monaten und Schlussrate bei vorgegebener Rate.

    Die Schlussrate darf die Rate um die Cent-Rundung übersteigen (ein halber
    Cent je bisheriger Rate samt Zinsen), damit die Rate aus „Laufzeit
    vorgegeben“ wieder dieselbe Laufzeit und Schlussrate ergibt. Eine Rate über
    dem Kreditbetrag ist ein Eingabefehler.
    """
    if rate > amount:
        raise ValidationError(
            f"Die Rate darf nicht höher als der Kreditbetrag ({format_euro(amount)}) sein."
        )
    monthly = _monthly_rate(interest)
    if rate <= round_cents(amount * monthly):
        raise ValidationError(
            "Die Rate muss größer als die Zinsen des ersten Monats "
            f"({format_euro(amount * monthly)}) sein, sonst wird der Kredit nie getilgt."
        )

    growth = 1 + monthly
    balance = amount
    rounding = Decimal(0)
    for month in range(1, MAX_MONTHS + 1):
        due = round_cents(balance * growth)
        overshoot = round_cents(due - rate)
        if overshoot <= round_cents(rounding):
            return month, due
        balance = balance * growth - rate
        rounding = rounding * growth + HALF_CENT

    raise ValidationError(
        f"Mit dieser Rate dauert die Tilgung länger als {MAX_MONTHS} Monate. "
        "Bitte eine höhere Rate eingeben."
    )


def _total_interest(amount: Decimal, rate: Decimal, months: int, final: Decimal) -> Decimal:
    """Gesamtzinsen: alle Raten minus Kreditbetrag, nie negativ."""
    return max(Decimal(0), round_cents((months - 1) * rate + final - amount))


def _euro(label: str, value: Decimal) -> ResultItem:
    """Ergebniszeile mit einem Euro-Betrag."""
    return ResultItem(label, format_euro(value), value)


def _plan_items(
    first: ResultItem, amount: Decimal, rate: Decimal, months: int, final: Decimal
) -> tuple[ResultItem, ...]:
    """Einzelwerte eines Ratenkredits; die Schlussrate steht hier immer dabei."""
    return (
        first,
        _euro("Schlussrate", final),
        _euro("Zinsen gesamt", _total_interest(amount, rate, months, final)),
    )


def _plan_summary(
    first: str,
    amount: Decimal,
    rate: Decimal,
    months: int,
    final: Decimal,
    always_final: bool = False,
) -> str:
    """
    Ergebnistext eines Ratenkredits.

    Bei /F310/ wird die Schlussrate nur genannt, wenn sie von der Rate
    abweicht; bei /F320/ ist sie immer Teil der Ausgabe.
    """
    total_interest = _total_interest(amount, rate, months, final)
    parts = [first]
    if always_final or final != rate:
        parts.append(f"Schlussrate {format_euro(final)}")
    parts.append(f"Zinsen gesamt {format_euro(total_interest)}")
    return "; ".join(parts)


def _einmalige_rueckzahlung(values: Sequence[Decimal]) -> FunctionResult:
    """Rückzahlungsbetrag und Zinsen bei einmaliger Rückzahlung berechnen."""
    amount, interest, months = values[0], values[1], int(values[2])
    total_interest = round_cents(amount * interest / HUNDRED * months / MONTHS_PER_YEAR)
    repayment = round_cents(amount + total_interest)
    return FunctionResult(
        _credit_task(
            "Einmalige Rückzahlung", amount, interest, f"Laufzeit {_months_text(months)}"
        ),
        f"Rückzahlungsbetrag {format_euro(repayment)}; Zinsen gesamt {format_euro(total_interest)}",
        repayment,
        items=(_euro("Rückzahlungsbetrag", repayment), _euro("Zinsen gesamt", total_interest)),
    )


def _ratenkredit_laufzeit(values: Sequence[Decimal]) -> FunctionResult:
    """Monatsrate und Tilgungsplan eines Ratenkredits aus der Laufzeit berechnen."""
    amount, interest, months = values[0], values[1], int(values[2])
    rate, final = _installment_plan(amount, interest, months)
    return FunctionResult(
        _credit_task("Ratenkredit", amount, interest, f"Laufzeit {_months_text(months)}"),
        _plan_summary(f"Rate {format_euro(rate)}", amount, rate, months, final),
        rate,
        items=_plan_items(_euro("Rate", rate), amount, rate, months, final),
    )


def _ratenkredit_rate(values: Sequence[Decimal]) -> FunctionResult:
    """Laufzeit und Tilgungsplan eines Ratenkredits aus der Monatsrate berechnen."""
    amount, interest, rate = values
    months, final = _term_plan(amount, interest, rate)
    return FunctionResult(
        _credit_task("Ratenkredit", amount, interest, f"Rate {format_number(rate)} €"),
        _plan_summary(
            f"Laufzeit {_months_text(months)}", amount, rate, months, final, always_final=True
        ),
        Decimal(months),
        items=_plan_items(
            ResultItem("Laufzeit", _months_text(months), Decimal(months)),
            amount,
            rate,
            months,
            final,
        ),
    )


def _rate_up_to_amount(
    index: int, values: Sequence[Decimal], parameter: ParameterDef
) -> ParameterDef:
    """Die Rate darf höchstens so hoch wie der Kreditbetrag sein."""
    if index != 2 or not values:
        return parameter
    return replace(parameter, maximum=min(MAX_AMOUNT, values[0]))


def _check_installment(values: Sequence[Decimal]) -> None:
    """Eingaben für „Rate aus Laufzeit“ vorab prüfen, sobald alle drei Werte da sind."""
    if len(values) >= 3:
        _installment_plan(values[0], values[1], int(values[2]))


def _check_term(values: Sequence[Decimal]) -> None:
    """Eingaben für „Laufzeit aus Rate“ vorab prüfen, sobald alle drei Werte da sind."""
    if len(values) >= 3:
        _term_plan(values[0], values[1], values[2])


FUNCTIONS = (
    BranchFunction(
        key="einmalige_rueckzahlung",
        title="Einmalige Rückzahlung",
        description="Rückzahlungsbetrag und Zinsen bei Tilgung am Laufzeitende",
        help_text=(
            "Der Kredit wird am Ende der Laufzeit in einer Summe zurückgezahlt. "
            "Die Zinsen gesamt sind Kreditbetrag mal Zinssatz durch 100 mal Laufzeit in "
            "Monaten durch 12, auf Cent gerundet. "
            "Der Rückzahlungsbetrag ist Kreditbetrag plus Zinsen gesamt. "
            "Beispiel: 1000 € zu 12 % für 12 Monate ergeben 120,00 € Zinsen und 1120,00 €."
        ),
        parameters=(KREDITBETRAG, ZINSSATZ, LAUFZEIT),
        compute=_einmalige_rueckzahlung,
        example=((1000, 12, 12), 1120),
    ),
    BranchFunction(
        key="ratenkredit_laufzeit",
        title="Ratenkredit (Laufzeit vorgegeben)",
        description="Monatliche Rate und Zinsen aus Kreditbetrag, Zinssatz und Laufzeit",
        help_text=(
            "Die Rate wird als Annuität berechnet: Monatszins gleich Jahreszins durch 12, "
            "Rate gleich Kreditbetrag mal Monatszins geteilt durch "
            "(1 minus (1 plus Monatszins) hoch minus Laufzeit); bei 0 % ist die Rate "
            "Kreditbetrag durch Laufzeit. Die Rate wird auf Cent gerundet, die letzte Rate "
            "(Schlussrate) gleicht diese Rundung aus. Zinsen gesamt sind (Laufzeit minus 1) "
            "mal Rate plus Schlussrate minus Kreditbetrag."
        ),
        parameters=(KREDITBETRAG, ZINSSATZ, LAUFZEIT),
        compute=_ratenkredit_laufzeit,
        example=((12000, 10, 12), Decimal("1054.99")),
        check=_check_installment,
    ),
    BranchFunction(
        key="ratenkredit_rate",
        title="Ratenkredit (Rate vorgegeben)",
        description="Laufzeit, Schlussrate und Zinsen aus Kreditbetrag, Zinssatz und Rate",
        help_text=(
            "Jeden Monat wird die Restschuld um den Monatszins (Jahreszins durch 12) erhöht "
            "und um die Rate vermindert; die Anzahl der Monate ist die Laufzeit. "
            "Die letzte Zahlung (Schlussrate) ist die restliche Schuld samt Zinsen: höchstens "
            "die Rate oder um die Cent-Rundung der Rate mehr (ein halber Cent je Monat samt "
            "Zinsen). Zinsen gesamt sind (Laufzeit minus 1) mal Rate plus Schlussrate minus "
            "Kreditbetrag. Die Rate muss größer als die Zinsen des ersten Monats sein "
            "und darf nicht höher als der Kreditbetrag sein, "
            f"die Laufzeit darf höchstens {MAX_MONTHS} Monate betragen."
        ),
        parameters=(KREDITBETRAG, ZINSSATZ, RATE),
        compute=_ratenkredit_rate,
        example=((12000, 10, Decimal("1054.99")), 12),
        adjust=_rate_up_to_amount,
        check=_check_term,
    ),
)


class CreditModule(BranchModule):
    """Kreditberechnung: einmalige Rückzahlung und Ratenkredit."""

    key = "mod_credit"
    title = "Kreditberechnung"
    history_name = "Kreditrechner"
    order = 20

    def functions(self, mode: str | None = None) -> tuple[BranchFunction, ...]:
        """Funktionen des Moduls (Kap. 9.2)."""
        return FUNCTIONS


def branch_module() -> BranchModule:
    """Einstieg für das Modulregister: liefert ein ``CreditModule``."""
    return CreditModule()
