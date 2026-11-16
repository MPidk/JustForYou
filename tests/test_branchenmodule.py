import json

import pytest

from branchenmodule import mod_finance
from branchenmodule.mod_credit import CreditCalculator
from branchenmodule.mod_finance import FinanceCalculator
from branchenmodule.mod_grades import GradeCalculator
from branchenmodule.mod_it import ITCalculator
from branchenmodule.mod_mathfunctions import MathFunctions
from branchenmodule.mod_percent import (
    GROSS_FROM_NET,
    NET_FROM_GROSS,
    PERCENT_ADD,
    PERCENT_OF,
    PERCENT_RATE,
    PERCENT_SUBTRACT,
    PercentCalculator,
)
from grundrechner.mod_calcbase import CalculationError, ValidationError


@pytest.mark.parametrize(
    ("operator", "first", "second", "expected"),
    [
        (PERCENT_ADD, 200, 19, 238),
        (PERCENT_SUBTRACT, 200, 15, 170),
        (PERCENT_OF, 250, 12, 30),
        (PERCENT_RATE, 80, 20, 25),
    ],
)
def test_t20_to_t23_percent(operator, first, second, expected):
    assert PercentCalculator().calculate(operator, first, second).value == expected


def test_t24_gross_from_net():
    result = PercentCalculator().calculate(GROSS_FROM_NET, 100, 19)
    assert result.value == 119
    assert result.detail == "MwSt 19,00 €"


def test_t25_net_from_gross():
    result = PercentCalculator().calculate(NET_FROM_GROSS, 119, 19)
    assert result.value == 100
    assert result.detail == "MwSt 19,00 €"


@pytest.mark.parametrize(
    ("operator", "first", "second"),
    [(PERCENT_ADD, -1, 5), (PERCENT_SUBTRACT, 100, 101), (PERCENT_RATE, 0, 5), ("%x", 1, 1)],
)
def test_percent_rejects_invalid_values(operator, first, second):
    with pytest.raises(ValidationError):
        PercentCalculator().calculate(operator, first, second)


def test_t30_installment_by_annuity_formula():
    calculator = CreditCalculator()
    result = calculator.calculate(12000, 10, 12, None)
    assert round(result.value, 2) == 1054.99
    assert calculator.calculate_total_interest(12000, result.value, 12) == 659.88


def test_t31_negative_interest_is_rejected():
    with pytest.raises(ValidationError):
        CreditCalculator().calculate(12000, -5, 12, None)


def test_single_repayment():
    result = CreditCalculator().calculate_single_repayment(12000, 10, 12)
    assert result.value == 13200
    assert result.detail == "Zinsen gesamt 1200,00 €"


def test_term_with_final_installment():
    calculator = CreditCalculator()
    months = int(calculator.calculate(1000, 0, None, 300).value)
    assert months == 4
    assert calculator.calculate_final_installment(1000, 0, 300, months) == 100


def test_term_too_low_payment():
    with pytest.raises(CalculationError):
        CreditCalculator().calculate(12000, 10, None, 100)


@pytest.mark.parametrize(("value", "expected"), [(5, 120), (0, 1)])
def test_t40_t41_factorial(value, expected):
    assert MathFunctions().factorial(value).value == expected


@pytest.mark.parametrize("value", [2.5, -1, 171])
def test_t42_l70_factorial_rejects(value):
    with pytest.raises(ValidationError):
        MathFunctions().factorial(value)


def test_t43_square_root():
    assert MathFunctions().sqrt(2).value == 1.41421


def test_t44_square_root_negative():
    with pytest.raises(ValidationError):
        MathFunctions().sqrt(-4)


@pytest.mark.parametrize(("value", "expected"), [(0, 0), (1e300, 1e150), (0.0001, 0.01)])
def test_square_root_limits(value, expected):
    assert MathFunctions().sqrt(value).value == expected


def test_t45_power():
    assert MathFunctions().power(2, -2).value == 0.25


def test_power_errors():
    with pytest.raises(ValidationError):
        MathFunctions().power(0, -1)
    with pytest.raises(ValidationError):
        MathFunctions().power(-4, 0.5)
    with pytest.raises(CalculationError):
        MathFunctions().power(10.0, 400)
    with pytest.raises(ValidationError):
        MathFunctions().power(float("inf"), 1)
    with pytest.raises(ValidationError):
        MathFunctions().power(1, float("nan"))


def test_t46_primes():
    result = MathFunctions().primes(10, 30)
    assert result.detail == "11, 13, 17, 19, 23, 29"
    assert result.value == 6


def test_primes_limits():
    assert MathFunctions().primes(0, 2).detail == "2"
    assert MathFunctions().primes(24, 28).detail == "keine"
    assert MathFunctions().primes(0, 1000000).value == 78498


@pytest.mark.parametrize(("lower", "upper"), [(30, 10), (-1, 5), (0, 1000001)])
def test_primes_rejects(lower, upper):
    with pytest.raises(ValidationError):
        MathFunctions().primes(lower, upper)


def test_t47_decimal_to_fraction():
    assert MathFunctions().fraction_parts(0.125) == (False, 1, 8)
    assert MathFunctions().decimal_to_fraction(0.125).expression == "0.125 = 1/8"


def test_fraction_sign_and_mixed_number():
    assert MathFunctions().fraction_parts(-0.75) == (True, 3, 4)
    assert MathFunctions().fraction_parts(0) == (False, 0, 1)
    assert MathFunctions().decimal_to_fraction(1.5).expression == "1.5 = 1[1/2]"
    assert MathFunctions().decimal_to_fraction(-0.75).expression == "-0.75 = -3/4"


def test_fraction_rejects_infinity():
    with pytest.raises(ValidationError):
        MathFunctions().fraction_parts(float("inf"))


def test_fraction_to_decimal_rounds():
    assert MathFunctions().fraction_to_decimal("1/3").value == 0.333333
    assert MathFunctions().fraction_to_decimal("1[1/2]").value == 1.5


def test_t50_grades():
    calculator = GradeCalculator()
    calculator.read_grades_from_string("1; 2; 2; 3")
    assert calculator.get_count() == 4
    assert calculator.get_average() == 2
    assert calculator.get_recommended_points() == 2
    assert calculator.get_recommended_grade() == "5"


@pytest.mark.parametrize(("text", "grade"), [("15", "1+"), ("0", "6"), ("10, 11", "2"), ("8", "3")])
def test_grades_map_points_to_grade(text, grade):
    calculator = GradeCalculator()
    calculator.read_grades_from_string(text)
    assert calculator.get_recommended_grade() == grade


@pytest.mark.parametrize("text", ["16", "-1", "abc", "2.5", "", "  ", "1, 99"])
def test_grades_only_0_to_15(text):
    with pytest.raises(ValidationError):
        GradeCalculator().read_grades_from_string(text)


def test_grades_empty_average():
    assert GradeCalculator().get_average() == 0.0


class Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self):
        return self.payload


def set_response(monkeypatch, payload):
    monkeypatch.setattr(mod_finance, "urlopen", lambda *_args, **_kwargs: Response(payload))


def meta(**values):
    return {"chart": {"result": [{"meta": values}]}}


def test_currency_conversion(monkeypatch):
    set_response(monkeypatch, {"rates": {"USD": 1.1165}})
    assert FinanceCalculator().calculate("EUR", 100, "USD").value == 111.65


def test_l100_network_error(monkeypatch):
    def fail(*_args, **_kwargs):
        raise TimeoutError

    monkeypatch.setattr(mod_finance, "urlopen", fail)
    with pytest.raises(CalculationError):
        FinanceCalculator().calculate("EUR", 100, "USD")
    with pytest.raises(CalculationError):
        FinanceCalculator().get_stock_quote("SAP.DE")


def test_stock_quote(monkeypatch):
    set_response(
        monkeypatch, meta(regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR")
    )
    result = FinanceCalculator().get_stock_quote("SAP.DE")
    assert result.value == 210.75
    assert result.detail == "-2,32 %"


def test_stock_quote_rising(monkeypatch):
    set_response(monkeypatch, meta(regularMarketPrice=110, chartPreviousClose=100, currency="EUR"))
    assert FinanceCalculator().get_stock_quote("SAP.DE").detail == "+10,00 %"


@pytest.mark.parametrize(
    "payload",
    [
        {"chart": {"result": []}},
        meta(regularMarketPrice=1, chartPreviousClose=1, currency="USD"),
        meta(regularMarketPrice=1, chartPreviousClose=0, currency="EUR"),
    ],
)
def test_stock_quote_unusable(monkeypatch, payload):
    set_response(monkeypatch, payload)
    with pytest.raises(CalculationError):
        FinanceCalculator().get_stock_quote("SAP.DE")


def test_credit_computes_principal():
    assert round(CreditCalculator().calculate(None, 10, 12, 1054.99).value) == 12000


def test_credit_computes_interest_rate():
    assert round(CreditCalculator().calculate(12000, None, 12, 1054.99).value, 1) == 10.0


def test_credit_computes_final_payment():
    result = CreditCalculator().calculate(12000, 10, 12, 500, True, None)
    assert result.expression == "Zielrate"
    assert result.value > 0


def test_credit_rate_with_final_payment():
    assert CreditCalculator().calculate(12000, 10, 12, None, True, 2000).value < 1054.99


def test_credit_without_interest():
    assert CreditCalculator().calculate(1200, 0, 12, None).value == 100


def test_credit_needs_exactly_one_missing_value():
    with pytest.raises(ValidationError):
        CreditCalculator().calculate(1200, 10, 12, 100)


@pytest.mark.parametrize(
    "values",
    [(0, 10, 12, None), (100, 10, 0, None), (100, 10, None, 0), (100, 10, 12, None, True, -1)],
)
def test_credit_rejects_invalid_values(values):
    with pytest.raises(ValidationError):
        CreditCalculator().calculate(*values)


def test_it_memory_and_units():
    calculator = ITCalculator()
    size = calculator.calculate_memory(24, 1920, 1080, 25, 10)
    assert size == 1555200000
    assert calculator.bytes_to_mb(size) == 1555.2
    assert calculator.bytes_to_kib(2048) == 2
    assert calculator.bytes_to_mib(1048576) == 1
    assert calculator.bytes_to_gib(1073741824) == 1
    assert calculator.bytes_to_kb(1000) == 1
    assert calculator.bytes_to_gb(1000000000) == 1


@pytest.mark.parametrize(
    "values",
    [(0, 1, 1, 1, 1), (1, 0, 1, 1, 1), (1, 1, 1, 0, 1), (1, 1, 1, 1, 0)],
)
def test_it_memory_rejects_invalid_values(values):
    with pytest.raises(ValidationError):
        ITCalculator().calculate_memory(*values)


def history_payload(stamps, closes):
    return {
        "chart": {"result": [{"timestamp": stamps, "indicators": {"quote": [{"close": closes}]}}]}
    }


def test_stock_history_skips_missing_values(monkeypatch):
    set_response(
        monkeypatch, history_payload([1786345200, 1786431600, 1786518000], [179.5, None, 181.25])
    )
    history = FinanceCalculator().get_stock_history("SAP.DE")
    assert [price for _day, price in history] == [179.5, 181.25]


@pytest.mark.parametrize(
    "payload",
    [
        {"chart": {"result": []}},
        {"chart": {"result": [{}]}},
        history_payload([1786345200], [179.5]),
    ],
)
def test_stock_history_unusable(monkeypatch, payload):
    set_response(monkeypatch, payload)
    with pytest.raises(CalculationError):
        FinanceCalculator().get_stock_history("SAP.DE")


def test_stock_history_invalid_json(monkeypatch):
    class Broken(Response):
        def read(self):
            return b"kein json"

    monkeypatch.setattr(mod_finance, "urlopen", lambda *_a, **_k: Broken({}))
    with pytest.raises(CalculationError):
        FinanceCalculator().get_stock_history("SAP.DE")


def test_it_scaled_units():
    calculator = ITCalculator()
    assert calculator.decimal_size(999) == (999, "B")
    value, unit = calculator.decimal_size(6220800)
    assert (round(value, 4), unit) == (6.2208, "MB")
    assert calculator.binary_size(1048576) == (1, "MiB")
    assert calculator.binary_size(1024**7)[1] == "EiB"
