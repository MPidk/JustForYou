from grundrechner.mod_basiccalc import BasicCalculator
from branchenmodule.mod_credit import CreditCalculator
from branchenmodule.mod_it import ITCalculator
from branchenmodule.mod_finance import FinanceCalculator


def main():

    basic = BasicCalculator()
    credit = CreditCalculator()
    it = ITCalculator()
    finance = FinanceCalculator()

    # -------------------------
    # Grundrechner
    # -------------------------

    result = basic.calculate(
        "2 + 4 * 2.6 - 2 * (0.5 - 2)"
    )

    print("Grundrechner:")
    print(result.value)

    # -------------------------
    # Kreditrechner
    # -------------------------

    result = credit.calculate(
        kreditbetrag=12000,
        zinssatz=10,
        laufzeit=12,
        ratenhoehe=None,
        is_zielrate=False,
        zielrate=0,
        zinsen=None
    )

    print("\nKreditrechner:")
    print(result.value, result.unit)


    # -------------------------
    # IT-Rechner
    # -------------------------

    result = it.calculate(
        farbtiefe=24,
        breite=1920,
        hoehe=1080,
        fps=30,
        zeit=10,
        speicherbedarf=None,
        dateigroesse=None
    )

    print("\nIT-Rechner:")
    print(result.value, result.unit)

    # -------------------------
    # Finanzrechner
    # -------------------------

    result = finance.calculate(
        quellwaehrung="EUR",
        quellbetrag=100,
        zielwaehrung="USD"
    )

    print("\nFinanzrechner:")
    print(result.value, result.unit)


if __name__ == "__main__":
    main()
