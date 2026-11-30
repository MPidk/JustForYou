"""Auswahlliste zum Tippen: feste Listen filtern, Online-Suche im Hintergrund (Aktien)."""

import threading
from decimal import Decimal

import pytest
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtTest import QTest

from eingabemodul.input_panel import InputPanel
from eingabemodul.input_select import MAX_HITS, MAX_VISIBLE_ITEMS
from grundrechner.mod_calcbase import (
    BranchFunction,
    FunctionResult,
    ParameterDef,
    SearchHit,
    encode_code,
)

LABELS = (
    "EUR · Euro",
    "USD · US-Dollar",
    "GBP · Britisches Pfund",
    "CHF · Schweizer Franken",
    "JPY · Japanischer Yen",
    "CAD · Kanadischer Dollar",
    "SEK · Schwedische Krone",
)
APPLE = SearchHit("AAPL", "Apple Inc. · AAPL · NASDAQ")
APPLE_DE = SearchHit("APC.DE", "Apple Inc. · APC.DE · XETRA")


def _result(values):
    return FunctionResult(task="Test", result="ok", value=sum(values))


class FakeSearch:
    """Suchfunktion für die Tests: zählt Aufrufe, kann warten oder scheitern."""

    def __init__(self, hits=(APPLE, APPLE_DE)):
        self.hits = hits
        self.calls = []
        self.release = threading.Event()
        self.release.set()
        self.error = None

    def __call__(self, text, timeout):
        self.calls.append((text, timeout))
        self.release.wait(5)
        if self.error is not None:
            raise self.error
        return self.hits


def currency_function():
    return BranchFunction(
        key="waehrung",
        title="Währung",
        description="",
        help_text="",
        parameters=(ParameterDef("Quellwährung", choices=LABELS), ParameterDef("Betrag")),
        compute=_result,
    )


def stock_function(search):
    return BranchFunction(
        key="aktie",
        title="Aktie",
        description="",
        help_text="",
        parameters=(
            ParameterDef("Aktie", search=search),
            ParameterDef("Betrag"),
        ),
        compute=_result,
    )


@pytest.fixture
def make_panel(qt_app):
    created = []

    def make(function):
        host = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(host)
        panel = InputPanel()
        layout.addWidget(panel)
        host.resize(420, 640)
        host.show()
        panel.start(function)
        created.append(host)
        return panel

    yield make
    QtCore.QThreadPool.globalInstance().waitForDone(5000)
    for host in created:
        host.close()
        host.deleteLater()


@pytest.fixture
def qt_app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def settle():
    for _ in range(5):
        QtWidgets.QApplication.processEvents()


def finish_search(panel):
    """Tipp-Pause überspringen, auf den Thread-Pool warten und die Antwort zustellen."""
    if panel._search_timer.isActive():
        panel._run_search()
    QtCore.QThreadPool.globalInstance().waitForDone(5000)
    settle()


def type_into(panel, text):
    QTest.keyClicks(panel.cmb_choice.lineEdit(), text)


def texts(panel):
    return [panel.cmb_choice.itemText(row) for row in range(panel.cmb_choice.count())]


# Feste Liste (z. B. Währungen)


def test_typing_happens_in_the_dropdown_itself(make_panel):
    panel = make_panel(currency_function())
    assert panel.cmb_choice.isEditable()
    assert not panel.frm_select.isHidden()
    edits = panel.frm_select.findChildren(QtWidgets.QLineEdit)
    assert edits == [panel.cmb_choice.lineEdit()]
    assert texts(panel) == list(LABELS)
    assert panel.cmb_choice.currentText() == "EUR · Euro"
    assert panel.cmb_choice.maxVisibleItems() == MAX_VISIBLE_ITEMS


def test_typing_filters_the_dropdown_and_takes_the_first_match(make_panel):
    panel = make_panel(currency_function())
    panel.cmb_choice.lineEdit().selectAll()
    type_into(panel, "dollar")
    assert panel.cmp_choice.completionCount() == 2
    assert panel.lbl_search.isHidden()
    panel.btn_choice_ok.click()
    assert panel.values() == [1]
    assert panel.lst_values.item(0).text() == "Quellwährung: USD · US-Dollar"


def test_chosen_entry_from_the_list_is_taken(make_panel):
    panel = make_panel(currency_function())
    panel.cmb_choice.setCurrentIndex(LABELS.index("CAD · Kanadischer Dollar"))
    QTest.keyClick(panel.cmb_choice.lineEdit(), QtCore.Qt.Key.Key_Return)
    assert panel.values() == [5]


def test_text_without_match_is_not_taken(make_panel):
    panel = make_panel(currency_function())
    panel.cmb_choice.lineEdit().selectAll()
    type_into(panel, "xyz")
    assert panel.lbl_search.text() == "Keine passende Auswahl."
    assert panel.choose_selected() is False
    assert panel.values() == []
    assert "Bitte zuerst einen Eintrag wählen" in panel.lbl_error.text()


def test_back_shows_the_former_choice(make_panel):
    panel = make_panel(currency_function())
    panel.cmb_choice.setCurrentIndex(3)
    panel.btn_choice_ok.click()
    assert panel.go_back()
    assert panel.cmb_choice.currentText() == "CHF · Schweizer Franken"
    panel.btn_choice_ok.click()
    assert panel.values() == [3]


# Online-Suche (z. B. Aktien)


def test_search_runs_in_background_after_a_pause(make_panel):
    search = FakeSearch()
    panel = make_panel(stock_function(search))
    assert panel.cmb_choice.count() == 0
    assert "Apple" in panel.cmb_choice.lineEdit().placeholderText()
    type_into(panel, "apple")
    assert search.calls == []
    assert panel._search_timer.isActive()
    assert panel.lbl_search.text() == "Suche läuft …"
    finish_search(panel)
    assert search.calls == [("apple", 5.0)]
    assert texts(panel) == [APPLE.text, APPLE_DE.text]
    assert panel.cmb_choice.currentText() == "apple"
    assert panel.lbl_search.text().startswith("2 Treffer")


def test_enter_takes_the_first_hit_of_the_typed_text(make_panel):
    panel = make_panel(stock_function(FakeSearch()))
    type_into(panel, "apple")
    finish_search(panel)
    QTest.keyClick(panel.cmb_choice.lineEdit(), QtCore.Qt.Key.Key_Return)
    assert panel.values() == [encode_code("AAPL")]
    assert panel.lst_values.item(0).text() == f"Aktie: {APPLE.text}"


def test_picked_hit_is_taken(make_panel):
    panel = make_panel(stock_function(FakeSearch()))
    type_into(panel, "apple")
    finish_search(panel)
    panel.cmb_choice.setCurrentIndex(1)
    panel.btn_choice_ok.click()
    assert panel.values() == [encode_code("APC.DE")]


def test_enter_while_typing_starts_the_search_instead_of_choosing(make_panel):
    search = FakeSearch()
    panel = make_panel(stock_function(search))
    type_into(panel, "apple")
    QTest.keyClick(panel.cmb_choice.lineEdit(), QtCore.Qt.Key.Key_Return)
    assert panel.values() == []
    QtCore.QThreadPool.globalInstance().waitForDone(5000)
    settle()
    assert search.calls == [("apple", 5.0)]


def test_short_text_does_not_search(make_panel):
    search = FakeSearch()
    panel = make_panel(stock_function(search))
    type_into(panel, "a")
    finish_search(panel)
    assert search.calls == []
    assert "Mindestens 2 Zeichen" in panel.lbl_search.text()
    assert panel.choose_selected() is False


def test_late_answer_for_old_text_is_dropped(make_panel):
    search = FakeSearch()
    search.release.clear()
    panel = make_panel(stock_function(search))
    type_into(panel, "ap")
    panel._run_search()
    type_into(panel, "x")
    search.hits = (SearchHit("APX", "Old"),)
    search.release.set()
    QtCore.QThreadPool.globalInstance().waitForDone(5000)
    settle()
    assert panel.cmb_choice.count() == 0
    assert panel.choose_selected() is False
    assert panel.values() == []


def test_search_error_is_shown_without_crash(make_panel):
    search = FakeSearch()
    search.error = OSError("Die Aktiensuche ist fehlgeschlagen.")
    panel = make_panel(stock_function(search))
    type_into(panel, "apple")
    finish_search(panel)
    assert panel.lbl_search.text() == "Die Aktiensuche ist fehlgeschlagen."
    assert panel.cmb_choice.count() == 0
    assert panel.is_active()


def test_same_text_is_answered_from_the_cache(make_panel):
    search = FakeSearch()
    panel = make_panel(stock_function(search))
    type_into(panel, "apple")
    finish_search(panel)
    panel.cmb_choice.lineEdit().clear()
    type_into(panel, "Apple")
    assert not panel._search_timer.isActive()
    assert len(texts(panel)) == 2
    assert len(search.calls) == 1


def test_list_stays_small_for_fast_unfolding(make_panel):
    many = tuple(SearchHit(f"A{n}", f"Aktie {n}") for n in range(200))
    panel = make_panel(stock_function(FakeSearch(many)))
    type_into(panel, "aktie")
    finish_search(panel)
    assert panel.cmb_choice.count() == MAX_HITS
    panel.cmb_choice.showPopup()
    settle()
    assert panel.cmb_choice.view().isVisible()
    panel.cmb_choice.hidePopup()


def test_back_offers_the_former_hit_again(make_panel):
    panel = make_panel(stock_function(FakeSearch()))
    type_into(panel, "apple")
    finish_search(panel)
    panel.btn_choice_ok.click()
    assert panel.go_back()
    assert panel.cmb_choice.currentText() == APPLE.text
    panel.btn_choice_ok.click()
    assert panel.values() == [encode_code("AAPL")]


def test_letters_typed_elsewhere_go_into_the_dropdown(make_panel):
    panel = make_panel(stock_function(FakeSearch()))
    event = QtGui.QKeyEvent(
        QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_S, QtCore.Qt.KeyboardModifier.NoModifier, "s"
    )
    assert panel.handle_key(event)
    assert panel.cmb_choice.currentText() == "s"


def test_search_value_cannot_come_from_a_number(make_panel):
    panel = make_panel(stock_function(FakeSearch()))
    assert not panel.accepts_numbers()
    assert panel.offer_value(Decimal(5)) is False
    assert "ist eine Auswahl" in panel.lbl_error.text()
    assert panel.le_value.isHidden()
    assert panel.btn_side.isHidden()


def test_cancel_during_search_ignores_the_answer(make_panel):
    search = FakeSearch()
    search.release.clear()
    panel = make_panel(stock_function(search))
    type_into(panel, "apple")
    panel._run_search()
    panel.cancel()
    search.release.set()
    QtCore.QThreadPool.globalInstance().waitForDone(5000)
    settle()
    assert not panel.is_active()
    assert panel.cmb_choice.count() == 0
