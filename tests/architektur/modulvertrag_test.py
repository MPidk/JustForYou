"""Vertrag der Branchenmodule (Kap. 9.2): Funktionen vollständig, beschrieben und selbst prüfbar."""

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
from grundrechner.mod_calcbase import BranchModule, encode_code, to_decimal
from tests.branchenmodule.finanz_netz import HISTORY, fake_network, meta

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
    "waehrung": (0, 1, 100),
    "aktienkurs": (encode_code("SAP.DE"), 0),
}


def modulname(modul):
    return modul.__name__.rsplit(".", 1)[-1]


def alle_funktionen(nur_mit_beispiel=False):
    gefunden = []
    for modul in FUNKTIONEN:
        branche = modul.branch_module()
        for modus in branche.modes or (None,):
            for funktion in branche.functions(modus):
                if nur_mit_beispiel and funktion.example is None:
                    continue
                name = f"{funktion.key} ({modus})" if modus else funktion.key
                gefunden.append(pytest.param(funktion, id=name))
    return gefunden


@pytest.mark.parametrize("modul", FUNKTIONEN, ids=modulname)
def test_modul_bietet_seine_funktionen_an(modul):
    branche = modul.branch_module()
    assert isinstance(branche, BranchModule)
    for modus in branche.modes or (None,):
        assert tuple(funktion.key for funktion in branche.functions(modus)) == FUNKTIONEN[modul]


def test_unbekannte_funktion():
    with pytest.raises(KeyError):
        mod_percent.branch_module().function("gibt_es_nicht")


@pytest.mark.parametrize("funktion", alle_funktionen())
def test_funktion_ist_beschrieben(funktion):
    assert 0 < len(funktion.description) <= 80
    assert funktion.help_text.endswith(".")


@pytest.mark.parametrize("funktion", alle_funktionen(nur_mit_beispiel=True))
def test_rechenbeispiel_fuer_den_selbsttest_stimmt(funktion):
    eingaben, erwartet = funktion.example
    assert funktion.run([to_decimal(wert) for wert in eingaben]).value == to_decimal(erwartet)


@pytest.mark.parametrize("funktion", alle_funktionen())
def test_ergebnis_liefert_eindeutige_einzelwerte(monkeypatch, funktion):
    fake_network(
        monkeypatch,
        frankfurter={"rates": {"USD": 1.1165}},
        **{
            "range=1d": meta(regularMarketPrice=210.75, chartPreviousClose=215.75, currency="EUR"),
            "range=3mo": HISTORY,
        },
    )
    ergebnis = funktion.run([to_decimal(wert) for wert in EINGABEN[funktion.key]])
    beschriftungen = [item.label for item in ergebnis.items]
    assert beschriftungen and len(beschriftungen) == len(set(beschriftungen))
    assert isinstance(ergebnis.value, Decimal)
    assert ergebnis.value in [item.value for item in ergebnis.items]
