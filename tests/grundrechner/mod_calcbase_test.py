"""Gemeinsame Regeln aller Rechner: Runden, Zahlenformat, Definitionsbereich, Modulvertrag.

Anforderungen /M110/, /F120/, /F130/ und Kap. 9.2 (Vertrag der Branchenmodule).
"""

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
    CODE_MAX_LENGTH,
    BranchFunction,
    BranchModule,
    FunctionResult,
    ParameterDef,
    ValidationError,
    decode_code,
    encode_code,
    format_euro,
    format_number,
    format_plain,
    round_cents,
    round_significant,
    to_decimal,
)


@pytest.mark.parametrize(
    ("zahl", "gerundet"),
    [
        ("0.3333333", "0.333333"),
        ("1.414215", "1.41422"),
        ("1234567", "1.23457E+6"),
        ("0", "0"),
    ],
)
def test_m110_sechs_signifikante_stellen_kaufmaennisch(zahl, gerundet):
    assert round_significant(Decimal(zahl)) == Decimal(gerundet)


def test_cent_werden_kaufmaennisch_gerundet():
    assert round_cents(Decimal("1.005")) == Decimal("1.01")


def test_float_wird_ueber_seine_kurze_darstellung_umgewandelt():
    assert to_decimal(0.1) == Decimal("0.1")


@pytest.mark.parametrize(
    ("zahl", "text"),
    [
        ("15.4", "15,4"),
        ("-3", "-3"),
        ("0", "0"),
        ("1234570", "1234570"),
        ("7.25742E+306", "7,25742E+306"),
        ("1E-10", "1E-10"),
    ],
)
def test_zahl_mit_dezimalkomma(zahl, text):
    assert format_number(Decimal(zahl)) == text


def test_betrag_in_euro():
    assert format_euro(Decimal("1050.167")) == "1050,17 €"


def test_zahl_fuer_ausdruecke_ohne_exponent():
    assert format_plain(Decimal("1E-10")) == "0,0000000001"
    assert format_plain(Decimal("-2.5E16")) == "−25000000000000000"


@pytest.mark.parametrize("kuerzel", ["AAPL", "SAP.DE", "BRK-B", "^GDAXI", "Z" * CODE_MAX_LENGTH])
def test_aktienkuerzel_wird_verlustfrei_zur_zahl(kuerzel):
    assert decode_code(encode_code(kuerzel)) == kuerzel


@pytest.mark.parametrize("kuerzel", ["", "aapl", "A B", "Z" * (CODE_MAX_LENGTH + 1)])
def test_ungueltiges_kuerzel(kuerzel):
    with pytest.raises(ValidationError):
        encode_code(kuerzel)


@pytest.mark.parametrize("wert", ["0", "-1", "1.5", "41"])
def test_zahl_ist_kein_kuerzel(wert):
    with pytest.raises(ValidationError):
        decode_code(Decimal(wert))


class ParameterDefTest:
    @pytest.mark.parametrize(
        ("definition", "wert"),
        [
            (ParameterDef("Zinssatz", minimum=0), "-5"),
            (ParameterDef("Grundwert", minimum=0, minimum_exclusive=True), "0"),
            (ParameterDef("Prozentsatz", maximum=100), "101"),
            (ParameterDef("Laufzeit", integer=True), "12.5"),
            (ParameterDef("Binärzahl", digits="01"), "102"),
            (ParameterDef("Einheit", choices=("B", "KiB")), "2"),
            (ParameterDef("Zahl"), "Infinity"),
        ],
    )
    def test_f130_wert_ausserhalb_des_definitionsbereichs(self, definition, wert):
        with pytest.raises(ValidationError, match=definition.name):
            definition.check(Decimal(wert))

    def test_f130_wert_innerhalb_des_definitionsbereichs(self):
        ParameterDef("Prozentsatz", minimum=0, maximum=100).check(Decimal("100"))
        ParameterDef("Einheit", choices=("B", "KiB")).check(Decimal("1"))

    def test_f120_gesperrte_tasten_folgen_aus_dem_definitionsbereich(self):
        laufzeit = ParameterDef("Laufzeit", minimum=1, integer=True)
        assert (laufzeit.allows_negative, laufzeit.allows_decimal) == (False, False)
        basis = ParameterDef("Basis")
        assert (basis.allows_negative, basis.allows_decimal) == (True, True)

    def test_suchparameter_nimmt_nur_ein_kuerzel_an(self):
        aktie = ParameterDef("Aktie", search=lambda _text, _timeout: ())
        aktie.check(encode_code("AAPL"))
        with pytest.raises(ValidationError, match="Treffer der Suche"):
            aktie.check(Decimal("1.5"))


def summe(werte):
    return FunctionResult("Summe", "", sum(werte, Decimal(0)))


SUMME = BranchFunction(
    key="summe",
    title="Summe",
    description="",
    help_text="",
    parameters=(ParameterDef("a", minimum=0), ParameterDef("b", minimum=0)),
    compute=summe,
)


class BranchFunctionTest:
    def test_funktion_rechnet_mit_allen_eingaben(self):
        assert SUMME.run([Decimal(2), Decimal(3)]).value == 5

    def test_funktion_rechnet_nicht_mit_fehlenden_eingaben(self):
        with pytest.raises(ValidationError, match="fehlen"):
            SUMME.run([Decimal(2)])

    def test_funktion_prueft_jede_eingabe_erneut(self):
        with pytest.raises(ValidationError, match="b:"):
            SUMME.run([Decimal(2), Decimal(-3)])


FUNKTIONEN = {
    mod_percent: (
        "prozent_dazu",
        "prozent_weg",
        "prozent_davon",
        "prozent_satz",
        "brutto_aus_netto",
        "netto_aus_brutto",
    ),
    mod_credit: ("einmalige_rueckzahlung", "ratenkredit_laufzeit", "ratenkredit_rate"),
    mod_mathfunctions: ("fakultaet", "quadratwurzel", "potenz", "primzahlen"),
    mod_grades: ("notenauswertung",),
    mod_it: ("bilddateigroesse", "videodateigroesse", "zahlensysteme", "datenmengen"),
    mod_finance: ("waehrung", "aktienkurs"),
}

EINGABEN = {
    "prozent_dazu": (200, 19),
    "prozent_weg": (200, 15),
    "prozent_davon": (250, 12),
    "prozent_satz": (80, 20),
    "brutto_aus_netto": (100, 19),
    "netto_aus_brutto": (119, 19),
    "einmalige_rueckzahlung": (1000, 12, 12),
    "ratenkredit_laufzeit": (12000, 10, 12),
    "ratenkredit_rate": (12000, 10, Decimal("1054.99")),
    "fakultaet": (5,),
    "quadratwurzel": (2,),
    "potenz": (2, -2),
    "primzahlen": (10, 30),
    "notenauswertung": (1, 2, 3),
    "bilddateigroesse": (24, 1920, 1080),
    "videodateigroesse": (24, 1920, 1080, 25, 10),
    "zahlensysteme": (3, 10),
    "datenmengen": (1, 5),
}


def modulname(modul):
    return modul.__name__.rsplit(".", 1)[-1]


def alle_funktionen(nur_mit_beispiel=False, ohne_netz=False):
    gefunden = []
    for modul in FUNKTIONEN:
        branche = modul.branch_module()
        for modus in branche.modes or (None,):
            for funktion in branche.functions(modus):
                if nur_mit_beispiel and funktion.example is None:
                    continue
                if ohne_netz and funktion.background:
                    continue
                name = f"{funktion.key} ({modus})" if modus else funktion.key
                gefunden.append(pytest.param(funktion, id=name))
    return gefunden


class BranchModuleTest:
    @pytest.mark.parametrize("modul", FUNKTIONEN, ids=modulname)
    def test_modul_bietet_seine_funktionen_an(self, modul):
        branche = modul.branch_module()
        assert isinstance(branche, BranchModule)
        for modus in branche.modes or (None,):
            assert tuple(funktion.key for funktion in branche.functions(modus)) == FUNKTIONEN[modul]

    def test_unbekannte_funktion(self):
        with pytest.raises(KeyError):
            mod_percent.branch_module().function("gibt_es_nicht")

    @pytest.mark.parametrize("funktion", alle_funktionen())
    def test_funktion_ist_beschrieben(self, funktion):
        assert 0 < len(funktion.description) <= 80
        assert funktion.help_text.endswith(".")

    @pytest.mark.parametrize("funktion", alle_funktionen(nur_mit_beispiel=True))
    def test_rechenbeispiel_fuer_den_selbsttest_stimmt(self, funktion):
        eingaben, erwartet = funktion.example
        assert funktion.run([to_decimal(wert) for wert in eingaben]).value == to_decimal(erwartet)

    @pytest.mark.parametrize("funktion", alle_funktionen(ohne_netz=True))
    def test_ergebnis_liefert_eindeutige_einzelwerte(self, funktion):
        ergebnis = funktion.run([to_decimal(wert) for wert in EINGABEN[funktion.key]])
        beschriftungen = [item.label for item in ergebnis.items]
        assert beschriftungen and len(beschriftungen) == len(set(beschriftungen))
        assert isinstance(ergebnis.value, Decimal)
        assert ergebnis.value in [item.value for item in ergebnis.items]
