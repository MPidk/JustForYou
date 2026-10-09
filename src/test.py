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

    result = credit.calculate(
        kreditbetrag=None
    )

    print("Grundrechner:")
    print(result.value)




if __name__ == "__main__":
    main()
