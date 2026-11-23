import json
import time
from datetime import date
from decimal import Decimal

import pytest

from branchenmodule import (
    mod_credit,
    mod_finance,
    mod_grades,
    mod_it,
    mod_mathfunctions,
    mod_percent,
)
from grundrechner.mod_calcbase import (
    DECIMAL_DIGITS,
    BranchModule,
    CalculationError,
    FunctionResult,
    ResultItem,
    ValidationError,
    round_significant,
    to_decimal,
)

MODULES = (mod_percent, mod_credit, mod_mathfunctions, mod_grades, mod_it, mod_finance)


def decimals(values):
    return [to_decimal(value) for value in values]


def run(module, key, values, mode=None):
    return module.branch_module().function(key, mode).run(decimals(values))


def parameter(module, key, index, values=(), mode=None):
    return module.branch_module().function(key, mode).parameter(index, decimals(values))


@pytest.mark.parametrize(
    ("module", "key", "title", "modes", "function_keys"),
    [
        (
            mod_percent,
            "mod_percent",
            "Prozentrechnung",
            (),
            (
                "prozent_dazu",
                "prozent_weg",
                "prozent_davon",
                "prozent_satz",
                "brutto_aus_netto",
                "netto_aus_brutto",
            ),
        ),
        (
            mod_credit,
            "mod_credit",
            "Kreditberechnung",
            (),
            ("einmalige_rueckzahlung", "ratenkredit_laufzeit", "ratenkredit_rate"),
        ),
        (
            mod_mathfunctions,
            "mod_mathfunctions",
            "Mathematische Funktionen",
            (),
            ("fakultaet", "quadratwurzel", "potenz", "primzahlen"),
        ),
        (mod_grades, "mod_grades", "Schule", ("Noten 1–6", "Punkte 0–15"), ("notenauswertung",)),
        (
            mod_it,
            "mod_it",
            "Informationstechnik",
            (),
            ("bilddateigroesse", "videodateigroesse", "zahlensysteme", "datenmengen"),
        ),
        (mod_finance, "mod_finance", "Finanzrechner", (), ("waehrung", "aktienkurs")),
    ],
)
def test_module_contract(module, key, title, modes, function_keys):
    branch = module.branch_module()
    assert isinstance(branch, BranchModule)
    assert (branch.key, branch.title, branch.modes) == (key, title, modes)
    for mode in modes or (None,):
        functions = branch.functions(mode)
        assert tuple(function.key for function in functions) == function_keys
        for function in functions:
            assert function.title
            assert 0 < len(function.description) <= 80
            assert len(function.help_text) >= 120
            assert function.help_text.endswith(".")
            assert function.parameters
            assert function.background == (module is mod_finance)
            assert function.list_input == (module is mod_grades)


def test_unknown_function_key():
    with pytest.raises(KeyError):
        mod_percent.branch_module().function("gibt_es_nicht")


@pytest.mark.parametrize(
    ("module", "key", "values", "mode", "expected"),
    [
        (mod_percent, "prozent_dazu", [200, 19], None, 238),
        (mod_credit, "einmalige_rueckzahlung", [1000, 12, 12], None, 1120),
        (mod_mathfunctions, "fakultaet", [5], None, 120),
        (mod_grades, "notenauswertung", [1, 2, 2, 3], "Noten 1–6", Decimal("2.0")),
        (mod_it, "datenmengen", [1, mod_it.DATA_UNITS.index("MiB")], None, 1048576),
    ],
)
def test_registry_self_tests(module, key, values, mode, expected):
    result = run(module, key, values, mode)
    assert isinstance(result, FunctionResult)
    assert result.value == to_decimal(expected)


def test_registry_self_test_finance_without_network(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("kein Netzzugriff erwartet")

    monkeypatch.setattr(mod_finance, "urlopen", fail)
    euro = mod_finance.CURRENCIES.index("EUR")
    result = run(mod_finance, "waehrung", [euro, euro, 100])
    assert result.value == 100
    assert result.result == "100,00 EUR"


@pytest.mark.parametrize(
    ("key", "values", "expected", "text"),
    [
        ("prozent_dazu", [200, 19], 238, "238"),
        ("prozent_weg", [200, 15], 170, "170"),
        ("prozent_davon", [250, 12], 30, "30"),
        ("prozent_satz", [80, 20], 25, "25 %"),
    ],
)
def test_t20_to_t23_percent(key, values, expected, text):
    result = run(mod_percent, key, values)
    assert result.value == to_decimal(expected)
    assert result.result == text


def test_percent_task_text():
    assert run(mod_percent, "prozent_dazu", [200, 19]).task == (
        "% dazu: Grundwert 200, Prozentsatz 19 %"
    )
    assert run(mod_percent, "prozent_satz", [80, 20]).task == (
        "% Satz: Grundwert 80, Prozentwert 20"
    )


def test_t24_gross_from_net():
    result = run(mod_percent, "brutto_aus_netto", [100, 19])
    assert result.value == 119
    assert result.result == "119,00 €; MwSt 19,00 €"
    assert result.task == "Brutto aus Netto: Nettopreis 100 €, MwSt-Satz 19 %"


def test_t25_net_from_gross():
    result = run(mod_percent, "netto_aus_brutto", [119, 19])
    assert result.value == 100
    assert result.result == "100,00 €; MwSt 19,00 €"


def test_gross_from_net_keeps_cents_of_large_amounts():
    result = run(mod_percent, "brutto_aus_netto", [1234567.89, 19])
    assert result.result == "1469135,79 €; MwSt 234567,90 €"


@pytest.mark.parametrize(
    ("key", "values"),
    [
        ("prozent_dazu", [-1, 5]),
        ("prozent_dazu", [100, -5]),
        ("prozent_weg", [100, 101]),
        ("prozent_satz", [0, 5]),
        ("brutto_aus_netto", [-100, 19]),
    ],
)
def test_percent_rejects_invalid_values(key, values):
    with pytest.raises(ValidationError):
        run(mod_percent, key, values)


def test_percent_parameter_locks():
    weg = parameter(mod_percent, "prozent_weg", 1, [200])
    assert (weg.unit, weg.maximum, weg.allows_negative) == ("%", 100, False)
    assert weg.allows_decimal
    satz = parameter(mod_percent, "prozent_satz", 0)
    assert satz.minimum == 0 and satz.minimum_exclusive
    assert parameter(mod_percent, "brutto_aus_netto", 0).unit == "€"


def test_percent_rounds_exactly_with_decimal():
    result = run(mod_percent, "prozent_davon", [Decimal("526.55"), 19])
    assert result.value == Decimal("100.045")
    assert result.result == "100,045"


def test_every_result_value_is_decimal():
    for module, key, values, mode in ITEM_SAMPLES:
        if module is mod_finance:
            continue
        result = run(module, key, values, mode)
        assert isinstance(result.value, Decimal), key


def test_credit_plan_runs_in_decimal():
    rate, final = mod_credit._installment_plan(Decimal(12000), Decimal(10), 12)
    assert (rate, final) == (Decimal("1054.99"), Decimal("1055.00"))
    assert isinstance(rate, Decimal) and isinstance(final, Decimal)


def test_percent_overflow_is_calculation_error():
    with pytest.raises(CalculationError, match="zu groß"):
        run(mod_percent, "prozent_dazu", [1e308, 1e10])


def test_t30_installment_credit():
    result = run(mod_credit, "ratenkredit_laufzeit", [12000, 10, 12])
    assert result.value == Decimal("1054.99")
    assert result.task == "Ratenkredit: 12000 €, Zinsen 10 %, Laufzeit 12 Monate"
    assert result.result == (
        "Rate 1054,99 €; Schlussrate 1055,00 €; Zinsen gesamt 659,89 €"
    )


def test_installment_without_interest():
    result = run(mod_credit, "ratenkredit_laufzeit", [1200, 0, 12])
    assert result.value == 100
    assert result.result == "Rate 100,00 €; Zinsen gesamt 0,00 €"


def test_installment_final_rate_balances_rounding():
    result = run(mod_credit, "ratenkredit_laufzeit", [1000, 0, 3])
    assert result.value == Decimal("333.33")
    assert result.result == "Rate 333,33 €; Schlussrate 333,34 €; Zinsen gesamt 0,00 €"


def test_installment_single_month():
    result = run(mod_credit, "ratenkredit_laufzeit", [1200, 12, 1])
    assert result.value == 1212
    assert result.task.endswith("Laufzeit 1 Monat")


def test_installment_check_rejects_unusable_rates():
    function = mod_credit.branch_module().function("ratenkredit_laufzeit")
    with pytest.raises(ValidationError, match="Cent"):
        function.check(decimals([1206, 0, 1200]))
    with pytest.raises(ValidationError, match="zu groß"):
        function.check(decimals([1000, 1000, 1200]))
    assert function.check(decimals([12000])) is None


def test_t31_negative_interest_is_rejected():
    interest = parameter(mod_credit, "ratenkredit_laufzeit", 1, [12000])
    assert interest.allows_negative is False
    assert interest.unit == "% p. a."
    with pytest.raises(ValidationError, match="Zinssatz"):
        run(mod_credit, "ratenkredit_laufzeit", [12000, -5, 12])


def test_f120_term_is_positive_integer():
    term = parameter(mod_credit, "ratenkredit_laufzeit", 2, [12000, 10])
    assert term.allows_negative is False
    assert term.allows_decimal is False
    assert (term.unit, term.minimum, term.maximum) == ("Monate", 1, 1200)
    with pytest.raises(ValidationError):
        run(mod_credit, "ratenkredit_laufzeit", [12000, 10, 12.5])


def test_single_repayment():
    result = run(mod_credit, "einmalige_rueckzahlung", [1000, 12, 12])
    assert result.value == 1120
    assert result.result == "Rückzahlungsbetrag 1120,00 €; Zinsen gesamt 120,00 €"
    assert result.task == "Einmalige Rückzahlung: 1000 €, Zinsen 12 %, Laufzeit 12 Monate"


def test_credit_amount_must_be_positive():
    with pytest.raises(ValidationError, match="Kreditbetrag"):
        run(mod_credit, "einmalige_rueckzahlung", [0, 12, 12])


def test_term_from_rate():
    result = run(mod_credit, "ratenkredit_rate", [1000, 0, 300])
    assert result.value == 4
    assert result.task == "Ratenkredit: 1000 €, Zinsen 0 %, Rate 300 €"
    assert result.result == "Laufzeit 4 Monate; Schlussrate 100,00 €; Zinsen gesamt 0,00 €"


def test_term_from_rate_matches_annuity():
    result = run(mod_credit, "ratenkredit_rate", [12000, 10, 1055])
    assert result.value == 12
    assert result.result.startswith("Laufzeit 12 Monate; Schlussrate ")


def test_t30_rate_gives_back_term():
    result = run(mod_credit, "ratenkredit_rate", [12000, 10, 1054.99])
    assert result.value == 12
    assert result.result == "Laufzeit 12 Monate; Schlussrate 1055,00 €; Zinsen gesamt 659,89 €"


@pytest.mark.parametrize(
    "values", [[12000, 10, 12], [1000, 0, 3], [250000, 3.5, 360], [5000, 7.9, 48], [999, 0, 7]]
)
def test_term_from_rate_inverts_installment(values):
    installment = run(mod_credit, "ratenkredit_laufzeit", values)
    term = run(mod_credit, "ratenkredit_rate", [values[0], values[1], installment.value])
    assert term.value == to_decimal(values[2])
    assert term.result.split("; ")[-1] == installment.result.split("; ")[-1]
    assert "Schlussrate" in term.result


def test_rate_one_cent_too_low_needs_extra_month():
    result = run(mod_credit, "ratenkredit_rate", [1000, 0, 333.32])
    assert result.result == "Laufzeit 4 Monate; Schlussrate 0,04 €; Zinsen gesamt 0,00 €"


def test_term_from_rate_without_final_difference():
    result = run(mod_credit, "ratenkredit_rate", [1200, 0, 100])
    assert result.result == "Laufzeit 12 Monate; Schlussrate 100,00 €; Zinsen gesamt 0,00 €"


def test_term_rate_must_exceed_monthly_interest():
    function = mod_credit.branch_module().function("ratenkredit_rate")
    with pytest.raises(ValidationError, match="Zinsen des ersten Monats"):
        function.run(decimals([12000, 10, 100]))
    assert function.check(decimals([12000, 10])) is None


def test_term_rate_may_not_exceed_the_amount():
    function = mod_credit.branch_module().function("ratenkredit_rate")
    rate = function.parameter(2, decimals([1000, 5]))
    assert rate.maximum == 1000
    assert "höchstens 1000 €" in rate.range_text()
    with pytest.raises(ValidationError, match="höchstens 1000"):
        function.run(decimals([1000, 5, 1000.01]))
    with pytest.raises(ValidationError, match="nicht höher als der Kreditbetrag"):
        mod_credit._term_plan(Decimal(1000), Decimal(5), Decimal(1200))
    assert run(mod_credit, "ratenkredit_rate", [1000, 0, 1000]).value == 1


def test_term_limited_to_1200_months():
    with pytest.raises(ValidationError, match="1200 Monate"):
        run(mod_credit, "ratenkredit_rate", [12000, 1, 10.5])


def test_removed_credit_apis():
    assert not hasattr(mod_credit, "CreditCalculator")


@pytest.mark.parametrize(("value", "expected"), [(5, 120), (0, 1)])
def test_t40_t41_factorial(value, expected):
    result = run(mod_mathfunctions, "fakultaet", [value])
    assert result.value == to_decimal(expected)
    assert result.result == str(expected)


def test_t42_factorial_parameter_is_integer():
    number = parameter(mod_mathfunctions, "fakultaet", 0)
    assert number.allows_decimal is False
    assert number.allows_negative is False
    with pytest.raises(ValidationError):
        run(mod_mathfunctions, "fakultaet", [2.5])


def test_l70_factorial_limit():
    assert run(mod_mathfunctions, "fakultaet", [170]).result == "7,25742E+306"
    with pytest.raises(ValidationError, match="170"):
        run(mod_mathfunctions, "fakultaet", [171])


def test_t43_square_root():
    result = run(mod_mathfunctions, "quadratwurzel", [2])
    assert result.value == Decimal("1.41421")
    assert result.result == "1,41421"
    assert result.task == "Quadratwurzel: √2"


def test_t44_square_root_negative():
    assert parameter(mod_mathfunctions, "quadratwurzel", 0).allows_negative is False
    with pytest.raises(ValidationError):
        run(mod_mathfunctions, "quadratwurzel", [-4])
    with pytest.raises(ValidationError):
        mod_mathfunctions.square_root(Decimal(-4))


@pytest.mark.parametrize(
    ("value", "expected"), [(0, 0), (1e300, Decimal("1e150")), (0.0001, Decimal("0.01"))]
)
def test_square_root_limits(value, expected):
    assert run(mod_mathfunctions, "quadratwurzel", [value]).value == to_decimal(expected)


def test_t45_power():
    result = run(mod_mathfunctions, "potenz", [2, -2])
    assert result.value == Decimal("0.25")
    assert result.task == "Potenz: 2 hoch -2"


def test_power_negative_base_with_integer_exponent():
    assert run(mod_mathfunctions, "potenz", [-2, 3]).value == -8


@pytest.mark.parametrize("values", [[0, -1], [-4, 0.5]])
def test_power_check(values):
    function = mod_mathfunctions.branch_module().function("potenz")
    with pytest.raises(ValidationError):
        function.check(decimals(values))
    with pytest.raises(ValidationError):
        function.run(decimals(values))


def test_power_too_large():
    with pytest.raises(CalculationError, match="zu groß"):
        run(mod_mathfunctions, "potenz", [10, 400])


def test_t46_primes():
    result = run(mod_mathfunctions, "primzahlen", [10, 30])
    assert result.result == "11, 13, 17, 19, 23, 29"
    assert result.value == 6
    assert result.task == "Primzahlen von 10 bis 30"


def test_primes_limits():
    assert run(mod_mathfunctions, "primzahlen", [0, 2]).result == "2"
    assert run(mod_mathfunctions, "primzahlen", [0, 1]).result == "keine Primzahl"
    assert run(mod_mathfunctions, "primzahlen", [24, 28]).result == "keine Primzahl"
    start = time.perf_counter()
    assert run(mod_mathfunctions, "primzahlen", [0, 1_000_000]).value == 78498
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize("values", [[30, 10], [0, 1_000_001], [-1, 5], [10.5, 10.2]])
def test_primes_rejects(values):
    with pytest.raises(ValidationError):
        run(mod_mathfunctions, "primzahlen", values)


def test_primes_limits_may_have_a_comma():
    for index in (0, 1):
        limit = parameter(mod_mathfunctions, "primzahlen", index, [10][:index])
        assert limit.allows_decimal is True
        assert limit.allows_negative is False
    result = run(mod_mathfunctions, "primzahlen", [2.5, 10.7])
    assert result.task == "Primzahlen von 2,5 bis 10,7"
    assert result.result == "3, 5, 7"
    assert run(mod_mathfunctions, "primzahlen", [2, 2.9]).result == "2"
    assert run(mod_mathfunctions, "primzahlen", [7.1, 7.9]).result == "keine Primzahl"


def test_decimal_to_fraction_is_left_to_the_basic_calculator():
    keys = [function.key for function in mod_mathfunctions.branch_module().functions()]
    assert "dezimal_zu_bruch" not in keys
    assert not hasattr(mod_mathfunctions, "DEZIMALZAHL")


def test_removed_math_apis():
    assert not hasattr(mod_mathfunctions, "MathFunctions")


def test_t50_grades():
    result = run(mod_grades, "notenauswertung", [1, 2, 2, 3], "Noten 1–6")
    assert result.result == "Anzahl 4; Durchschnitt 2,00; Empfehlung 2"
    assert result.value == Decimal("2.0")
    assert result.task == "Notenauswertung (Noten): 1; 2; 2; 3"


def test_t51_points():
    result = run(mod_grades, "notenauswertung", [10, 11, 12], "Punkte 0–15")
    assert result.result == "Anzahl 3; Durchschnitt 11,00; Empfehlung 11 Punkte (Note 2)"
    assert result.value == Decimal("11.0")
    assert result.task == "Notenauswertung (Punkte): 10; 11; 12"


def test_grades_default_mode_is_grades():
    function = mod_grades.branch_module().function("notenauswertung")
    assert function.parameters[0].name == "Note"
    with pytest.raises(ValueError, match="Modus"):
        mod_grades.branch_module().functions("Prozent")


def test_grades_repeat_last_parameter():
    function = mod_grades.branch_module().function("notenauswertung", "Noten 1–6")
    assert function.repeat_last
    assert function.parameter(7, [1] * 7).name == "Note"
    assert not function.is_complete(0)
    assert function.is_complete(1)
    with pytest.raises(ValidationError, match="fehlen"):
        function.run(decimals([]))


@pytest.mark.parametrize(
    ("mode", "name", "minimum", "maximum"),
    [("Noten 1–6", "Note", 1, 6), ("Punkte 0–15", "Notenpunkte", 0, 15)],
)
def test_grade_parameters(mode, name, minimum, maximum):
    grade = parameter(mod_grades, "notenauswertung", 0, mode=mode)
    assert (grade.name, grade.minimum, grade.maximum) == (name, minimum, maximum)
    assert grade.allows_decimal is False
    assert grade.allows_negative is False


@pytest.mark.parametrize(
    ("mode", "values"),
    [("Noten 1–6", [1, 7]), ("Noten 1–6", [0]), ("Noten 1–6", [2.5]), ("Punkte 0–15", [16])],
)
def test_grades_reject_out_of_range(mode, values):
    with pytest.raises(ValidationError):
        run(mod_grades, "notenauswertung", values, mode)


def test_grades_round_half_up():
    result = run(mod_grades, "notenauswertung", [2, 3], "Noten 1–6")
    assert result.result == "Anzahl 2; Durchschnitt 2,50; Empfehlung 3"
    result = run(mod_grades, "notenauswertung", [1, 2, 2], "Noten 1–6")
    assert result.value == Decimal("1.67")


@pytest.mark.parametrize(
    ("values", "grade"), [([15], "1+"), ([0], "6"), ([10, 11], "2"), ([8], "3")]
)
def test_points_map_to_grade(values, grade):
    result = run(mod_grades, "notenauswertung", values, "Punkte 0–15")
    assert result.result.endswith(f"(Note {grade})")


def test_removed_grade_apis():
    assert not hasattr(mod_grades, "GradeCalculator")


def number_system(name):
    return [system[0] for system in mod_it.NUMBER_SYSTEMS].index(name)


def test_t60_number_systems():
    result = run(mod_it, "zahlensysteme", [number_system("Dezimal (10)"), 10])
    assert "1010₂" in result.result
    assert "101₃" in result.result
    assert "12₈" in result.result
    assert result.result == "1010₂; 101₃; 12₈; 10₁₀"
    assert result.value == 10
    assert result.task == "Zahlensysteme: 10₁₀"


@pytest.mark.parametrize(
    ("system", "typed", "expected"),
    [
        ("Binär (2)", 1010, 10),
        ("Ternär (3)", 2102, 65),
        ("Oktal (8)", 777, 511),
        ("Binär (2)", 0, 0),
    ],
)
def test_number_systems_read_source_system(system, typed, expected):
    result = run(mod_it, "zahlensysteme", [number_system(system), typed])
    assert result.value == to_decimal(expected)


def test_number_systems_choices():
    source = parameter(mod_it, "zahlensysteme", 0)
    assert source.choices == ("Binär (2)", "Ternär (3)", "Oktal (8)", "Dezimal (10)")
    assert source.allows_negative is False


@pytest.mark.parametrize(
    ("system", "digits", "name"),
    [
        ("Binär (2)", "01", "Binärzahl"),
        ("Ternär (3)", "012", "Ternärzahl"),
        ("Oktal (8)", "01234567", "Oktalzahl"),
        ("Dezimal (10)", DECIMAL_DIGITS, "Dezimalzahl"),
    ],
)
def test_number_systems_adjust_digits(system, digits, name):
    number = parameter(mod_it, "zahlensysteme", 1, [number_system(system)])
    assert (number.digits, number.name) == (digits, name)
    assert number.allows_decimal is False
    assert number.allows_negative is False
    assert number.maximum == 999_999_999_999_999


def test_number_systems_reject_wrong_digits():
    with pytest.raises(ValidationError, match="Ziffern 0, 1"):
        run(mod_it, "zahlensysteme", [number_system("Binär (2)"), 102])
    with pytest.raises(ValidationError):
        run(mod_it, "zahlensysteme", [number_system("Dezimal (10)"), 10**15])


def test_number_systems_own_conversion():
    assert mod_it.digits_in_base(10, 2) == [1, 0, 1, 0]
    assert mod_it.read_in_base(12, 8) == 10
    with pytest.raises(ValidationError):
        mod_it.read_in_base(19, 8)


def test_t61_data_amounts():
    result = run(mod_it, "datenmengen", [1, mod_it.DATA_UNITS.index("MiB")])
    assert "1.048.576 B" in result.result
    assert "1,04858 MB" in result.result
    assert result.result == "1.048.576 B; 1 MiB; 1,04858 MB"
    assert result.value == 1048576
    assert result.task == "Datenmengen: 1 MiB"


def test_data_amount_units():
    unit = parameter(mod_it, "datenmengen", 1, [1])
    assert unit.choices == ("b", "B", "kB", "KiB", "MB", "MiB", "GB", "GiB", "TB", "TiB")
    assert run(mod_it, "datenmengen", [8, 0]).result == "1 B"
    assert run(mod_it, "datenmengen", [1, mod_it.DATA_UNITS.index("TB")]).result == (
        "1.000.000.000.000 B; 931,323 GiB; 1 TB"
    )
    with pytest.raises(ValidationError):
        run(mod_it, "datenmengen", [-1, 1])


def test_image_file_size():
    result = run(mod_it, "bilddateigroesse", [24, 1920, 1080])
    assert result.value == 6220800
    assert result.result == "6.220.800 B; 5,93262 MiB; 6,2208 MB"
    assert result.task == "Bilddateigröße: 24 Bit, 1920 × 1080 px"


def test_video_file_size():
    result = run(mod_it, "videodateigroesse", [24, 1920, 1080, 25, 10])
    assert result.value == 1555200000
    assert result.result == "1.555.200.000 B; 1,44839 GiB; 1,5552 GB"
    assert result.task == "Videodateigröße: 24 Bit, 1920 × 1080 px, 25 Bilder/s, 10 s"


def test_file_size_parameters():
    function = mod_it.branch_module().function("videodateigroesse")
    units = [definition.unit for definition in function.parameters]
    assert units == ["Bit", "px", "px", "Bilder/s", "s"]
    assert [definition.integer for definition in function.parameters] == [
        True, True, True, False, False,
    ]
    with pytest.raises(ValidationError):
        function.run(decimals([24, 1920, 1080, 0, 10]))


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, "0"), (999, "999"), (1000, "1.000"), (1234567.5, "1.234.570"), (0.125, "0,125")],
)
def test_format_grouped(value, expected):
    assert mod_it.format_grouped(to_decimal(value)) == expected


def test_removed_it_apis():
    assert not hasattr(mod_it, "ITCalculator")


class Response:
    def __init__(self, payload):
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self):
        return self.payload


def fake_network(monkeypatch, **payloads):
    calls = []

    def urlopen(request, timeout):
        url = request if isinstance(request, str) else request.full_url
        calls.append((url, timeout))
        for marker, payload in payloads.items():
            if marker in url:
                if isinstance(payload, Exception):
                    raise payload
                return Response(payload)
        raise AssertionError(url)

    monkeypatch.setattr(mod_finance, "urlopen", urlopen)
    return calls


def currency(code):
    return mod_finance.CURRENCIES.index(code)


def test_currency_conversion(monkeypatch):
    calls = fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}})
    result = run(mod_finance, "waehrung", [currency("EUR"), currency("USD"), 100])
    assert result.value == Decimal("111.65")
    assert result.result == "111,65 USD (Kurs 1 EUR = 1,1165 USD)"
    assert result.task == "Währung: 100,00 EUR in USD"
    assert calls[0][1] == 5


def test_currency_amount_unit_follows_source(monkeypatch):
    amount = parameter(mod_finance, "waehrung", 2, [currency("USD"), currency("EUR")])
    assert amount.unit == "USD"
    assert amount.allows_negative is False
    assert parameter(mod_finance, "waehrung", 0).choices == mod_finance.CURRENCIES


@pytest.mark.parametrize(
    "payload", [TimeoutError(), OSError("offline"), b"kein json", {"rates": {}}]
)
def test_l100_currency_errors(monkeypatch, payload):
    fake_network(monkeypatch, frankfurter=payload)
    with pytest.raises(CalculationError):
        run(mod_finance, "waehrung", [currency("EUR"), currency("USD"), 100])


def meta(**values):
    return {"chart": {"result": [{"meta": values}]}}


def history_payload(stamps, closes):
    return {
        "chart": {"result": [{"timestamp": stamps, "indicators": {"quote": [{"close": closes}]}}]}
    }


HISTORY = history_payload([1786345200, 1786431600, 1786518000], [179.5, None, 181.25])


def stock(symbol):
    return mod_finance.STOCKS.index(symbol)


def test_stock_quote_with_history(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR"),
            "range=3mo": HISTORY,
        },
    )
    result = run(mod_finance, "aktienkurs", [stock("SAP.DE")])
    assert result.value == Decimal("210.75")
    assert result.result == "Kurs 210,75 €; Tagesentwicklung -2,32 %"
    assert result.task == "Aktienkurs: SAP.DE"
    assert result.series is not None
    assert result.series.title == "SAP.DE · Schlusskurs in €, letzte 3 Monate"
    assert result.series.unit == "€"
    points = result.series.points
    assert [price for _day, price in points] == [Decimal("179.5"), Decimal("181.25")]
    assert all(isinstance(day, date) for day, _price in points)


def test_stock_quote_rising_without_history(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=110, chartPreviousClose=100, currency="EUR"),
            "range=3mo": TimeoutError(),
        },
    )
    result = run(mod_finance, "aktienkurs", [stock("SAP.DE")])
    assert result.result == "Kurs 110,00 €; Tagesentwicklung +10,00 %"
    assert result.series is None


@pytest.mark.parametrize(
    "payload",
    [
        {"chart": {"result": []}},
        {"chart": {"result": [{}]}},
        meta(regularMarketPrice=1, chartPreviousClose=1, currency="USD"),
        meta(regularMarketPrice=1, chartPreviousClose=0, currency="EUR"),
        TimeoutError(),
        b"kein json",
    ],
)
def test_stock_quote_unusable(monkeypatch, payload):
    fake_network(monkeypatch, **{"range=1d": payload, "range=3mo": HISTORY})
    with pytest.raises(CalculationError):
        run(mod_finance, "aktienkurs", [stock("SAP.DE")])


@pytest.mark.parametrize(
    "payload",
    [{"chart": {"result": []}}, {"chart": {"result": [{}]}}, history_payload([1786345200], [1])],
)
def test_stock_history_unusable(monkeypatch, payload):
    fake_network(monkeypatch, **{"range=3mo": payload})
    with pytest.raises(CalculationError):
        mod_finance.stock_history("SAP.DE")


def test_stock_history_after_deadline(monkeypatch):
    fake_network(monkeypatch)
    with pytest.raises(CalculationError, match="Zeitüberschreitung"):
        mod_finance.stock_history("SAP.DE", 0)


def test_removed_finance_apis():
    assert not hasattr(mod_finance, "FinanceCalculator")


def test_f320_always_names_the_final_rate():
    result = run(mod_credit, "ratenkredit_rate", [1000, 0, 250])
    assert result.result == "Laufzeit 4 Monate; Schlussrate 250,00 €; Zinsen gesamt 0,00 €"


def items(result):
    return [(item.label, item.text, item.value) for item in result.items]


def test_grades_accept_list_input_in_both_modes():
    for mode, example in (("Noten 1–6", "„1, 2, 2, 3“"), ("Punkte 0–15", "„10, 11, 12“")):
        function = mod_grades.branch_module().function("notenauswertung", mode)
        assert function.list_input and function.repeat_last
        assert function.parameters[-1].integer
        assert "Liste" in function.help_text
        assert example in function.help_text


ITEM_SAMPLES = [
    (mod_percent, "prozent_dazu", [200, 19], None),
    (mod_percent, "prozent_weg", [200, 15], None),
    (mod_percent, "prozent_davon", [250, 12], None),
    (mod_percent, "prozent_satz", [80, 20], None),
    (mod_percent, "brutto_aus_netto", [100, 19], None),
    (mod_percent, "netto_aus_brutto", [119, 19], None),
    (mod_credit, "einmalige_rueckzahlung", [1000, 12, 12], None),
    (mod_credit, "ratenkredit_laufzeit", [12000, 10, 12], None),
    (mod_credit, "ratenkredit_rate", [12000, 10, 1054.99], None),
    (mod_mathfunctions, "fakultaet", [5], None),
    (mod_mathfunctions, "quadratwurzel", [2], None),
    (mod_mathfunctions, "potenz", [2, -2], None),
    (mod_mathfunctions, "primzahlen", [10, 30], None),
    (mod_grades, "notenauswertung", [1, 2, 2, 3], "Noten 1–6"),
    (mod_grades, "notenauswertung", [10, 11, 12], "Punkte 0–15"),
    (mod_it, "bilddateigroesse", [24, 1920, 1080], None),
    (mod_it, "videodateigroesse", [24, 1920, 1080, 25, 10], None),
    (mod_it, "zahlensysteme", [3, 10], None),
    (mod_it, "datenmengen", [1, 5], None),
    (mod_finance, "waehrung", [0, 1, 100], None),
    (mod_finance, "aktienkurs", [0], None),
]


def test_item_samples_cover_every_function():
    covered = {(module, key, mode) for module, key, _values, mode in ITEM_SAMPLES}
    expected = {
        (module, function.key, mode)
        for module in MODULES
        for mode in module.branch_module().modes or (None,)
        for function in module.branch_module().functions(mode)
    }
    assert covered == expected


@pytest.mark.parametrize(("module", "key", "values", "mode"), ITEM_SAMPLES)
def test_every_function_fills_items(monkeypatch, module, key, values, mode):
    fake_network(
        monkeypatch,
        frankfurter={"rates": {"USD": 1.1165}},
        **{
            "range=1d": meta(regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR"),
            "range=3mo": HISTORY,
        },
    )
    result = run(module, key, values, mode)
    assert result.items
    labels = [item.label for item in result.items]
    assert len(labels) == len(set(labels))
    for item in result.items:
        assert isinstance(item, ResultItem)
        assert item.label and item.text
        assert item.value is None or isinstance(item.value, Decimal)
    assert result.value in [item.value for item in result.items]


def test_percent_items():
    assert items(run(mod_percent, "prozent_dazu", [200, 19])) == [
        ("Vermehrter Grundwert", "238", 238),
        ("Prozentwert", "38", 38),
    ]
    assert items(run(mod_percent, "prozent_weg", [200, 15])) == [
        ("Verminderter Grundwert", "170", 170),
        ("Prozentwert", "30", 30),
    ]
    assert items(run(mod_percent, "prozent_davon", [250, 12])) == [("Prozentwert", "30", 30)]
    assert items(run(mod_percent, "prozent_satz", [80, 20])) == [("Prozentsatz", "25 %", 25)]


def test_vat_items():
    assert items(run(mod_percent, "brutto_aus_netto", [100, 19])) == [
        ("Bruttopreis", "119,00 €", 119),
        ("MwSt", "19,00 €", 19),
    ]
    assert items(run(mod_percent, "netto_aus_brutto", [119, 19])) == [
        ("Nettopreis", "100,00 €", 100),
        ("MwSt", "19,00 €", 19),
    ]


def test_t30_installment_items():
    assert items(run(mod_credit, "ratenkredit_laufzeit", [12000, 10, 12])) == [
        ("Rate", "1054,99 €", Decimal("1054.99")),
        ("Schlussrate", "1055,00 €", 1055),
        ("Zinsen gesamt", "659,89 €", Decimal("659.89")),
    ]


def test_installment_items_always_name_the_final_rate():
    result = run(mod_credit, "ratenkredit_laufzeit", [1200, 0, 12])
    assert "Schlussrate" not in result.result
    assert items(result)[1] == ("Schlussrate", "100,00 €", 100)


def test_term_and_single_repayment_items():
    assert items(run(mod_credit, "ratenkredit_rate", [12000, 10, 1054.99])) == [
        ("Laufzeit", "12 Monate", 12),
        ("Schlussrate", "1055,00 €", 1055),
        ("Zinsen gesamt", "659,89 €", Decimal("659.89")),
    ]
    assert items(run(mod_credit, "ratenkredit_rate", [1200, 0, 1200]))[0] == (
        "Laufzeit",
        "1 Monat",
        1,
    )
    assert items(run(mod_credit, "einmalige_rueckzahlung", [1000, 12, 12])) == [
        ("Rückzahlungsbetrag", "1120,00 €", 1120),
        ("Zinsen gesamt", "120,00 €", 120),
    ]


def test_math_items():
    assert items(run(mod_mathfunctions, "fakultaet", [5])) == [("Ergebnis", "120", 120)]
    assert items(run(mod_mathfunctions, "quadratwurzel", [2])) == [
        ("Ergebnis", "1,41421", Decimal("1.41421"))
    ]
    power = run(mod_mathfunctions, "potenz", [2, -2])
    assert items(power) == [("Ergebnis", "0,25", Decimal("0.25"))]


def test_t46_prime_items():
    assert items(run(mod_mathfunctions, "primzahlen", [10, 30])) == [
        ("Anzahl", "6", 6),
        ("Primzahlen", "11, 13, 17, 19, 23, 29", None),
    ]
    assert items(run(mod_mathfunctions, "primzahlen", [24, 28])) == [
        ("Anzahl", "0", 0),
        ("Primzahlen", "keine Primzahl", None),
    ]


def test_long_prime_list_keeps_every_entry_for_paging():
    primes = run(mod_mathfunctions, "primzahlen", [0, 1_000_000]).items[1]
    assert len(primes.entries) == 78498
    assert primes.entries[:3] == ("2", "3", "5")
    assert primes.entries[-1] == "999983"
    assert run(mod_mathfunctions, "fakultaet", [5]).items[0].entries == ()


def test_t50_grade_items():
    assert items(run(mod_grades, "notenauswertung", [1, 2, 2, 3], "Noten 1–6")) == [
        ("Anzahl", "4", 4),
        ("Durchschnitt", "2,00", Decimal("2.0")),
        ("Empfehlung", "2", 2),
    ]


def test_t51_point_items():
    assert items(run(mod_grades, "notenauswertung", [10, 11, 12], "Punkte 0–15")) == [
        ("Anzahl", "3", 3),
        ("Durchschnitt", "11,00", Decimal("11.0")),
        ("Empfehlung", "11 Punkte", 11),
        ("Note", "2", None),
    ]
    assert items(run(mod_grades, "notenauswertung", [1, 2], "Punkte 0–15"))[1:] == [
        ("Durchschnitt", "1,50", Decimal("1.5")),
        ("Empfehlung", "2 Punkte", 2),
        ("Note", "5", None),
    ]


def test_t60_number_system_items():
    result = run(mod_it, "zahlensysteme", [number_system("Dezimal (10)"), 10])
    assert items(result) == [
        ("Binär", "1010₂", 10),
        ("Ternär", "101₃", 10),
        ("Oktal", "12₈", 10),
        ("Dezimal", "10₁₀", 10),
    ]
    assert result.result == "; ".join(item.text for item in result.items)


def test_number_system_items_from_octal():
    result = run(mod_it, "zahlensysteme", [number_system("Oktal (8)"), 762])
    assert items(result) == [
        ("Binär", "111110010₂", 498),
        ("Ternär", "200110₃", 498),
        ("Oktal", "762₈", 498),
        ("Dezimal", "498₁₀", 498),
    ]


def test_t61_data_amount_items():
    result = run(mod_it, "datenmengen", [1, mod_it.DATA_UNITS.index("MiB")])
    assert items(result) == [
        ("Byte", "1.048.576 B", 1048576),
        ("Kibibyte", "1.024 KiB", 1024),
        ("Mebibyte", "1 MiB", 1),
        ("Gibibyte", "0,000976563 GiB", Decimal("0.000976563")),
        ("Tebibyte", "0,000000953674 TiB", Decimal("9.53674E-7")),
        ("Kilobyte", "1.048,58 kB", Decimal("1048.58")),
        ("Megabyte", "1,04858 MB", Decimal("1.04858")),
        ("Gigabyte", "0,00104858 GB", Decimal("0.00104858")),
        ("Terabyte", "0,00000104858 TB", Decimal("1.04858e-06")),
        ("Bit", "8.388.608 b", 8388608),
    ]


def test_data_amount_items_have_one_row_per_unit():
    result = run(mod_it, "datenmengen", [1, mod_it.DATA_UNITS.index("TB")])
    rows = {item.text.split(" ")[-1]: item.value for item in result.items}
    assert set(rows) == set(mod_it.DATA_UNITS)
    assert rows["GB"] == 1000
    assert rows["B"] == 10**12
    assert rows["b"] == 8 * 10**12
    assert rows["GiB"] == Decimal("931.323")


def test_file_size_items():
    assert items(run(mod_it, "bilddateigroesse", [24, 1920, 1080])) == [
        ("Byte", "6.220.800 B", 6220800),
        ("Binärpräfix", "5,93262 MiB", Decimal("5.93262")),
        ("Dezimalpräfix", "6,2208 MB", Decimal("6.2208")),
    ]
    assert items(run(mod_it, "videodateigroesse", [24, 1920, 1080, 25, 10])) == [
        ("Byte", "1.555.200.000 B", 1555200000),
        ("Binärpräfix", "1,44839 GiB", Decimal("1.44839")),
        ("Dezimalpräfix", "1,5552 GB", Decimal("1.5552")),
    ]


def test_currency_items(monkeypatch):
    fake_network(monkeypatch, frankfurter={"rates": {"USD": 1.1165}})
    result = run(mod_finance, "waehrung", [currency("EUR"), currency("USD"), 100])
    assert items(result) == [
        ("Zielbetrag", "111,65 USD", Decimal("111.65")),
        ("Wechselkurs", "1 EUR = 1,1165 USD", Decimal("1.1165")),
    ]
    same = run(mod_finance, "waehrung", [currency("EUR"), currency("EUR"), 100])
    assert items(same) == [("Zielbetrag", "100,00 EUR", 100), ("Wechselkurs", "1 EUR = 1 EUR", 1)]


def test_stock_items(monkeypatch):
    fake_network(
        monkeypatch,
        **{
            "range=1d": meta(regularMarketPrice=110, chartPreviousClose=100, currency="EUR"),
            "range=3mo": HISTORY,
        },
    )
    assert items(run(mod_finance, "aktienkurs", [stock("SAP.DE")])) == [
        ("Kurs", "110,00 €", 110),
        ("Tagesentwicklung", "+10,00 %", 10),
    ]


@pytest.mark.parametrize(
    ("base", "exponent"),
    [
        ("2", "0.5"),
        ("10", "0.3"),
        ("0.5", "2.5"),
        ("2", "-0.5"),
        ("27", "0.333333"),
        ("7", "1.5"),
        ("1E+300", "0.5"),
        ("0.001", "0.25"),
        ("123.456", "-2.75"),
        ("1.0001", "1000.5"),
    ],
)
def test_fractional_power_uses_own_series_and_matches_reference(base, exponent):
    base, exponent = Decimal(base), Decimal(exponent)
    expected = round_significant(base**exponent)
    assert round_significant(mod_mathfunctions.power_value(base, exponent)) == expected


@pytest.mark.parametrize(("base", "exponent"), [(2, 10), (3, -3), (Decimal("1.5"), 7), (-2, 5)])
def test_integer_power_by_squaring(base, exponent):
    assert mod_mathfunctions.integer_power(Decimal(base), exponent) == Decimal(base) ** exponent


def test_own_log_and_exp_are_inverse():
    for value in ("0.000123", "1", "2", "1234.5"):
        number = Decimal(value)
        back = mod_mathfunctions.exponential(mod_mathfunctions.natural_log(number))
        assert round_significant(back) == round_significant(number)


def test_huge_fractional_power_is_too_large():
    with pytest.raises(CalculationError, match="zu groß"):
        run(mod_mathfunctions, "potenz", [10, Decimal("400.5")])


def test_whole_limits_without_math_library():
    assert mod_mathfunctions.whole_limits(Decimal("2.5"), Decimal("10.7")) == (3, 10)
    assert mod_mathfunctions.whole_limits(Decimal(3), Decimal(10)) == (3, 10)
