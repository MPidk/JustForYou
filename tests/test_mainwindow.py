import json
import re
import threading
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from config import PALETTE_DARK, PALETTE_LIGHT
from PyQt6 import QtCore
from PyQt6.QtCore import QPoint, QSize, QThreadPool
from PyQt6.QtGui import (
    QColor,
    QFontDatabase,
    QFontMetrics,
    QPalette,
    QTextCursor,
    QTextDocument,
)
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QMenu, QMessageBox, QPushButton

from auslieferung.schemes import DARK, DEFAULT_SCHEME, LIGHT, SCHEMES
from branchenmodule import mod_finance
from database.storage import CalculationInputs
from eingabemodul.input_dialog import InputDialog
from eingabemodul.input_panel import InputPanel
from eingabemodul.side_calculator import SideCalculatorDialog
from grundrechner.mod_calcbase import CalculationError, Series, encode_code, to_decimal
from mainwindow import history_column, mainwindow
from mainwindow.appearance_dialog import Appearance, AppearanceDialog
from mainwindow.calculator import KEY_MAX, KEY_MIN, SEGMENT_FAMILY
from mainwindow.chart import SeriesChart
from mainwindow.history_column import (
    EDIT_CHOICE,
    INPUTS_ROLE,
    ITEMS_ROLE,
    NO_NUMBER_HINT,
    WEEKDAYS,
)
from mainwindow.mainwindow import Mainwindow, make_palette
from mainwindow.module_area import NOT_EDITABLE_MESSAGE
from mainwindow.shared import BRANCH_ROLE, COUNT_ROLE, RESULT_ROLE, TIME_ROLE
from modulregister.registry import all_branch_modules, known_modules

MOD_PERCENT = "mod_percent"
MOD_CREDIT = "mod_credit"
MOD_MATHFUNCTIONS = "mod_mathfunctions"
MOD_GRADES = "mod_grades"
MOD_IT = "mod_it"
MOD_FINANCE = "mod_finance"

KEYS = {
    "0": "btn_calc_0",
    "1": "btn_calc_1",
    "2": "btn_calc_2",
    "3": "btn_calc_3",
    "4": "btn_calc_4",
    "5": "btn_calc_5",
    "6": "btn_calc_6",
    "7": "btn_calc_7",
    "8": "btn_calc_8",
    "9": "btn_calc_9",
    ",": "btn_calc_comma",
    "+": "btn_calc_add",
    "-": "btn_calc_subtract",
    "*": "btn_calc_multiply",
    "/": "btn_calc_divide",
    "(": "btn_calc_paren_open",
    ")": "btn_calc_paren_close",
    "=": "btn_calc_equals",
}


OBJECT_CHAR = "￼"
POINTS = "Punkte 0–15"
GRADES = "Noten 1–6"
SCHEMES_BY_KEY = {scheme.key: scheme for scheme in SCHEMES}
BLUE_DARK = SCHEMES_BY_KEY["blau"].dark_accent


def shown_text(window):
    return window.te_calc_display.toPlainText()


def press(window, keys):
    for key in keys:
        getattr(window, KEYS[key]).click()


def history(window):
    cursor = window.connection.cursor()
    cursor.execute("SELECT calculation, result, branch_id FROM CALCULATIONS ORDER BY id;")
    return cursor.fetchall()


def finish_background():
    QThreadPool.globalInstance().waitForDone()
    QApplication.processEvents()


def function_button(window, module, key):
    return window.module_pages[module].buttons[key]


def choice(window, module, function, index, label):
    return window.modules[module].function(function).parameters[index].choices.index(label)


@pytest.fixture
def warnings(monkeypatch):
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text: messages.append(text))
    return messages


@pytest.fixture
def asked(monkeypatch):
    """
    Ersetzt die Eingabe im Eingabemodul: Antworten je Funktions-Key.

    Eine Antwort beendet die Eingabe sofort mit diesen Werten, eine fehlende
    Antwort bricht ab. Eine Funktion als Antwort bekommt den Rückruf für
    Nebenrechnungen und liefert die Werte (oder None).
    """
    calls = []
    replies = {}

    def fake_start(panel, function, on_side_calculation=None, proposals=()):
        calls.append(
            SimpleNamespace(
                function=function,
                panel=panel,
                side=on_side_calculation,
                proposals=list(proposals),
            )
        )
        reply = replies.get(function.key)
        if callable(reply):
            reply = reply(on_side_calculation)
        if reply is None:
            panel.cancelled.emit()
        else:
            panel.finished.emit([to_decimal(value) for value in reply])

    monkeypatch.setattr(InputPanel, "start", fake_start)
    return SimpleNamespace(calls=calls, replies=replies)


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.data).encode("utf-8")


@pytest.fixture
def network(monkeypatch):
    """Netz für den Finanzrechner: Antwort erst nach ``release``, nie echte Aufrufe."""
    state = SimpleNamespace(release=threading.Event(), rates={"USD": 1.5}, fail=False)

    def fake_urlopen(_request, timeout):
        state.release.wait(5)
        if state.fail:
            raise OSError("offline")
        return FakeResponse({"rates": state.rates})

    monkeypatch.setattr(mod_finance, "urlopen", fake_urlopen)
    return state


def test_mainwindow_does_not_import_branch_modules():
    source = Path(mainwindow.__file__).read_text(encoding="utf-8")
    assert "from branchenmodule" not in source
    assert "import branchenmodule" not in source


def test_basic_calculation_is_saved(window):
    press(window, "2+3=")
    assert history(window) == [("2+3", "5", 1)]
    assert "= 5" in window.input_text
    assert "1" in window.status_calc_count.text()


def test_t10_basic_calculator(window):
    press(window, "2+4*2,6-2*(0,5-2)=")
    assert history(window) == [("2+4×2,6−2×(0,5−2)", "15,4", 1)]


def test_repeated_equals_saves_once(window):
    press(window, "2+3==")
    assert len(history(window)) == 1


def test_t12_error_is_not_saved(window, warnings):
    press(window, "5/0=")
    assert history(window) == []
    assert "Division" in warnings[0]


def test_operator_after_result_continues(window):
    press(window, "2+3=*2=")
    assert history(window)[-1] == ("5×2", "10", 1)


@pytest.mark.parametrize("expression", ["√4", "3!", "2^3"])
def test_basic_calculator_rejects_scientific_signs(window, warnings, expression):
    window._set_input(expression)
    press(window, "=")
    assert history(window) == []
    assert "Mathematische Funktionen" in warnings[0]


def test_removed_keys_and_menu_entries_are_gone(window):
    for name in (
        "btn_calc_transfer",
        "btn_math_power",
        "btn_math_sqrt",
        "btn_math_factorial",
        "btn_pct_add",
        "btn_vat_net_to_gross",
        "act_file_save",
        "act_math_power",
        "act_math_sqrt",
        "act_math_factorial",
        "tab_credit",
        "te_grades_points",
        "dsb_fx_source_amount",
    ):
        assert not hasattr(window, name), name
    assert not hasattr(window, "inherit_active")
    assert not hasattr(window, "apply_scale")
    menus = [action.text() for action in window.menu_view.actions()]
    assert "Größe" not in menus
    assert "Darstellung …" in menus


def test_default_shows_all_known_modules_in_order(window):
    keys = [spec.key for spec in known_modules()]
    assert list(window.module_pages) == keys
    assert window.stk_modules.count() == len(keys)
    titles = [button.text() for button in window.module_switch.buttons]
    assert titles == [window.modules[key].title for key in keys]


def test_only_loaded_modules_get_pages_and_menus(make_window):
    modules = all_branch_modules()
    window = make_window({MOD_GRADES: modules[MOD_GRADES], MOD_PERCENT: modules[MOD_PERCENT]})
    assert list(window.module_pages) == [MOD_GRADES, MOD_PERCENT]
    assert [button.text() for button in window.module_switch.buttons] == [
        "Schule",
        "Prozentrechnung",
    ]
    menus = [action.text() for action in window.menu_file_new.actions()]
    assert menus == ["Schule", "Prozentrechnung"]
    assert window.charts == {}
    for key in (MOD_CREDIT, MOD_FINANCE, MOD_MATHFUNCTIONS):
        assert key not in window.module_pages
        assert key not in window.module_menus


def test_without_modules_only_basic_calculator_remains(make_window):
    window = make_window({})
    assert window.module_pages == {}
    assert window.module_switch.isHidden() is True
    assert window.stk_modules.count() == 1
    assert window.menu_file_new.isEnabled() is False
    assert window.menu_file_new.actions() == []
    press(window, "1+1=")
    assert history(window) == [("1+1", "2", 1)]


def test_registered_module_stays_visible(make_window):
    window = make_window({MOD_CREDIT: all_branch_modules()[MOD_CREDIT]})
    page = window.module_pages[MOD_CREDIT]
    assert window.stk_modules.currentWidget() is page
    assert list(page.buttons) == [
        "einmalige_rueckzahlung",
        "ratenkredit_laufzeit",
        "ratenkredit_rate",
    ]
    assert len(window.module_menus[MOD_CREDIT].actions()) == 3


def test_every_given_module_gets_a_page(make_window):
    modules = all_branch_modules()
    window = make_window({"mod_unbekannt": modules[MOD_PERCENT], MOD_IT: modules[MOD_IT]})
    assert list(window.module_pages) == ["mod_unbekannt", MOD_IT]



def test_modules_bring_their_history_names():
    names = {key: module.branch_name for key, module in all_branch_modules().items()}
    assert names == {
        MOD_PERCENT: "Prozentrechner",
        MOD_CREDIT: "Kreditrechner",
        MOD_MATHFUNCTIONS: "Mathe-Rechner",
        MOD_GRADES: "Notenrechner",
        MOD_IT: "IT-Rechner",
        MOD_FINANCE: "Finanzrechner",
    }


def test_module_switch_selects_page(window):
    window.module_switch.buttons[2].click()
    assert window.stk_modules.currentWidget() is window.module_pages[MOD_MATHFUNCTIONS]
    window.show_module(MOD_PERCENT)
    assert window.module_switch.buttons[0].isChecked() is True


def test_function_buttons_show_title_and_description(window):
    button = function_button(window, MOD_PERCENT, "prozent_dazu")
    assert button.lbl_title.text() == "% dazu"
    assert button.lbl_description.text() == "Grundwert um einen Prozentsatz erhöhen"
    assert button.property("role") == "function"


def test_function_click_saves_entry_and_shows_result(window, asked):
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    assert history(window) == [("% dazu: Grundwert 200, Prozentsatz 19 %", "238", 4)]
    assert asked.calls[0].panel is window.input_panel
    assert window.last_result == 238
    assert window.input_text.endswith("\n= 238")
    assert window.just_calculated is True
    assert entry_index(window, 0, 0).data(BRANCH_ROLE) == "Prozentrechner"


def test_ans_continues_with_module_result(window, asked):
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    press(window, "+2=")
    assert history(window)[-1] == ("238+2", "240", 1)


def test_t80_cancel_creates_no_entry(window, asked):
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    assert len(asked.calls) == 1
    assert history(window) == []
    assert "abgebrochen" in window.status_bar.currentMessage()


def test_m120_calculation_error_creates_no_entry(window, asked, warnings):
    asked.replies["potenz"] = [0, -1]
    function_button(window, MOD_MATHFUNCTIONS, "potenz").click()
    assert history(window) == []
    assert "negativen Exponenten" in warnings[0]


def test_side_calculation_creates_nr_entry_that_can_be_reused(window, asked):
    def side_then_cancel(on_side_calculation):
        on_side_calculation("NR: 12×3", "36")

    asked.replies["prozent_dazu"] = side_then_cancel
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    assert history(window) == [("NR: 12×3", "36", 1)]
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "12×3"


def test_t10_side_calculator_writes_nr_entry(window):
    dialog = SideCalculatorDialog(window, window._save_side_calculation)
    dialog.type_text("2+4×2,6−2×(0,5−2)=")
    assert history(window) == [("NR: 2+4×2,6−2×(0,5−2)", "15,4", 1)]
    dialog.deleteLater()


def test_menu_entry_starts_function_on_its_page(window, asked):
    window.show_module(MOD_CREDIT)
    menu = window.module_menus[MOD_PERCENT]
    titles = [action.text() for action in menu.actions()]
    assert titles[:2] == ["% dazu", "% weg"]
    asked.replies["prozent_weg"] = [200, 15]
    menu.actions()[1].trigger()
    assert window.stk_modules.currentWidget() is window.module_pages[MOD_PERCENT]
    assert history(window) == [("% weg: Grundwert 200, Prozentsatz 15 %", "170", 4)]


def test_real_click_on_function_button_triggers_it(window, asked):
    window.show_module(MOD_MATHFUNCTIONS)
    asked.replies["fakultaet"] = [5]
    QApplication.processEvents()
    button = function_button(window, MOD_MATHFUNCTIONS, "fakultaet")
    QTest.mouseClick(button, QtCore.Qt.MouseButton.LeftButton)
    assert history(window) == [("Fakultät: 5!", "120", 7)]


def test_grades_mode_switch_changes_functions_and_is_saved(make_window, asked):
    grades = {MOD_GRADES: all_branch_modules()[MOD_GRADES]}
    window = make_window(grades)
    page = window.module_pages[MOD_GRADES]
    assert page.mode == GRADES
    assert page.mode_buttons[GRADES].isChecked() is True
    assert page.functions()[0].parameters[0].name == "Note"

    page.mode_buttons[POINTS].click()
    assert page.mode == POINTS
    assert page.functions()[0].parameters[0].name == "Notenpunkte"
    asked.replies["notenauswertung"] = [10, 11, 12]
    window.module_menus[MOD_GRADES].actions()[0].trigger()
    assert asked.calls[-1].function.parameters[0].name == "Notenpunkte"
    assert history(window)[0][1].endswith("Empfehlung 11 Punkte (Note 2)")
    assert history(window)[0][2] == 3

    again = make_window(grades)
    assert again.module_pages[MOD_GRADES].mode == POINTS
    assert again.module_pages[MOD_GRADES].mode_buttons[POINTS].isChecked() is True


def test_grades_button_uses_current_mode(make_window, asked):
    window = make_window({MOD_GRADES: all_branch_modules()[MOD_GRADES]})
    asked.replies["notenauswertung"] = [1, 2, 2, 3]
    function_button(window, MOD_GRADES, "notenauswertung").click()
    assert history(window)[0][0] == "Notenauswertung (Noten): 1; 2; 2; 3"


def start_currency(window, asked, target="USD"):
    source = mod_finance.CURRENCIES.index("EUR")
    goal = mod_finance.CURRENCIES.index(target)
    asked.replies["waehrung"] = [source, goal, 100]
    button = function_button(window, MOD_FINANCE, "waehrung")
    button.click()
    return button


def test_finance_runs_in_background(window, asked, network):
    button = start_currency(window, asked)
    assert button.isEnabled() is False
    assert "geladen" in window.status_bar.currentMessage()
    assert history(window) == []
    network.release.set()
    finish_background()
    assert button.isEnabled() is True
    assert history(window) == [
        ("Währung: 100,00 EUR in USD", "150,00 USD (Kurs 1 EUR = 1,5 USD)", 2)
    ]
    assert window.last_result == 150


def test_running_function_is_not_started_twice(window, asked, network):
    start_currency(window, asked)
    window.start_function(MOD_FINANCE, window.modules[MOD_FINANCE].function("waehrung"))
    assert len(asked.calls) == 1
    assert "läuft noch" in window.status_bar.currentMessage()
    network.release.set()
    finish_background()
    assert len(history(window)) == 1


def test_finance_network_error_shows_message_without_entry(window, asked, network, warnings):
    network.fail = True
    network.release.set()
    button = start_currency(window, asked)
    finish_background()
    assert history(window) == []
    assert "Wechselkurs" in warnings[0]
    assert button.isEnabled() is True


def test_currency_result_is_shown_while_history_is_locked(make_window, asked, network, warnings):
    window = make_window(locked=True)
    start_currency(window, asked)
    network.release.set()
    finish_background()
    assert window.input_text.endswith("= 150,00 USD")
    assert window.pending_entries == [
        ("Währung: 100,00 EUR in USD", "150,00 USD (Kurs 1 EUR = 1,5 USD)")
    ]
    assert warnings == []


def test_currency_error_is_reported_while_history_is_locked(make_window, asked, network, warnings):
    network.fail = True
    window = make_window(locked=True)
    start_currency(window, asked)
    network.release.set()
    finish_background()
    assert len(warnings) == 1
    assert "Wechselkurs" in warnings[0]


def test_result_after_closing_is_ignored(window, asked, network):
    start_currency(window, asked)
    window.close()
    network.release.set()
    finish_background()
    assert window.connection is None


def test_failure_after_closing_shows_no_message(window, asked, network, warnings):
    network.fail = True
    start_currency(window, asked)
    window.close()
    network.release.set()
    finish_background()
    assert warnings == []


CHART_HISTORY = [(date(2026, 8, 20) + timedelta(days=i), 180.0 + i * 0.75) for i in range(60)]
CHART_SERIES = Series("SAP.DE · Schlusskurs in €, letzte 3 Monate", tuple(CHART_HISTORY), "€")


def start_stock(window, asked, monkeypatch, history_result):
    price = Decimal("210.75")
    quote = mod_finance.StockQuote(price, price / Decimal("1.01"), "EUR", "")
    monkeypatch.setattr(mod_finance, "stock_quote", lambda _symbol, _timeout=0: quote)
    monkeypatch.setattr(mod_finance, "stock_history", history_result)
    asked.replies["aktienkurs"] = [encode_code("SAP.DE"), mod_finance.SHOW_EURO]
    function_button(window, MOD_FINANCE, "aktienkurs").click()
    finish_background()


def test_stock_function_fills_chart(window, asked, monkeypatch):
    start_stock(window, asked, monkeypatch, lambda _symbol, _timeout=0: CHART_HISTORY)
    chart = window.charts[MOD_FINANCE]
    assert chart.title == "SAP.DE · Schlusskurs in €, letzte 3 Monate"
    assert chart.history == CHART_HISTORY
    assert "Maximum 224,25 €" in chart.accessibleDescription()
    assert history(window) == [
        ("Aktienkurs: SAP.DE", "Kurs 210,75 €; Tagesentwicklung +1,00 %", 2)
    ]


def test_stock_without_history_clears_chart(window, asked, monkeypatch):
    window.charts[MOD_FINANCE].set_series(CHART_SERIES)

    def no_history(_symbol, _timeout=0):
        raise CalculationError("kein Verlauf")

    start_stock(window, asked, monkeypatch, no_history)
    assert window.charts[MOD_FINANCE].history == []
    assert window.charts[MOD_FINANCE].title == ""
    assert len(history(window)) == 1


def test_only_modules_with_series_get_a_chart(window):
    assert list(window.charts) == [MOD_FINANCE]
    chart = window.charts[MOD_FINANCE]
    assert chart.parent() is window.module_pages[MOD_FINANCE]
    assert "Aktienkurs" in chart.empty_text


def test_disabled_keys_look_disabled(window):
    for role in ("primary", "func", "op", "function"):
        button = QPushButton(window.centralWidget())
        button.setProperty("role", role)
        button.resize(120, 48)
        button.show()
        QApplication.processEvents()
        enabled = button.grab().toImage().pixelColor(60, 24)
        button.setEnabled(False)
        QApplication.processEvents()
        disabled = button.grab().toImage().pixelColor(60, 24)
        assert enabled != disabled, role
        assert disabled.saturation() < 60, role
        button.deleteLater()


def test_function_button_is_locked_while_running(window, asked, network):
    button = start_currency(window, asked)
    assert button.lbl_title.isEnabled() is False
    network.release.set()
    finish_background()
    assert button.lbl_title.isEnabled() is True


def appearance(window, size=10, scheme=None):
    return Appearance(window.appearance.family, size, scheme or window.appearance.scheme)


def polished_size(widget):
    widget.ensurePolished()
    return widget.font().pointSize()


def test_t90_font_size_applies_at_once_to_all_open_windows(window):
    window.start_function(MOD_PERCENT, window.modules[MOD_PERCENT].function("prozent_dazu"))
    side = SideCalculatorDialog(window)
    side.show()
    QApplication.processEvents()
    window.apply_appearance(appearance(window, 24))
    QApplication.processEvents()
    panel = window.input_panel
    assert polished_size(window.status_calc_count) == 24
    assert polished_size(window.menubar) == 24
    assert polished_size(panel.lbl_range) == 24
    assert polished_size(panel.le_value) == 24
    assert polished_size(side.lbl_result) == 24
    assert QApplication.font().pointSize() == 24
    assert "font-size: 24pt" in window.styleSheet()
    side.close()


def test_font_size_scales_other_sizes_in_the_same_ratio(window):
    window.apply_appearance(appearance(window, 20))
    sheet = window.styleSheet()
    assert "font-size: 20pt" in sheet
    assert 'QPushButton[role="digit"] { font-size: 52px;' in sheet
    assert 'QLabel[role="section"] { color: #FF9F0A; font-size: 22px;' in sheet
    assert window.btn_calc_7.minimumSize() == QSize(KEY_MIN, KEY_MIN)


def test_appearance_is_saved_and_restored(window, make_window):
    window.apply_appearance(appearance(window, 24, "blau"))
    again = make_window()
    assert again.appearance.size == 24
    assert again.appearance.scheme == "blau"
    assert "font-size: 24pt" in again.styleSheet()
    assert BLUE_DARK in again.styleSheet()


def test_appearance_dialog_changes_only_its_preview_until_apply(window, make_window, monkeypatch):
    seen = []

    def change_then_cancel(dialog):
        dialog.spn_size.setValue(24)
        dialog.set_scheme("blau")
        preview = dialog.frm_preview.styleSheet()
        seen.append((window.appearance, "font-size: 24pt" in preview, BLUE_DARK in preview))
        dialog.btn_cancel.click()
        return dialog.result()

    before = window.appearance
    monkeypatch.setattr(AppearanceDialog, "exec", change_then_cancel)
    window.open_appearance()
    assert seen == [(before, True, True)]
    assert window.appearance == before
    assert "font-size: 10pt" in window.styleSheet()
    assert make_window().appearance.size == 10


def test_appearance_dialog_apply_applies_and_saves(window, make_window, monkeypatch):
    def choose(dialog):
        dialog.spn_size.setValue(18)
        dialog.set_scheme("gruen")
        dialog.btn_apply.click()
        return dialog.result()

    monkeypatch.setattr(AppearanceDialog, "exec", choose)
    window.act_appearance.trigger()
    assert window.appearance.size == 18
    assert window.appearance.scheme == "gruen"
    assert "font-size: 18pt" in window.styleSheet()
    assert make_window().appearance.scheme == "gruen"


def test_appearance_dialog_reset_brings_back_the_defaults(window, monkeypatch):
    window.apply_appearance(Appearance("Courier New", 24, "blau"))

    def reset_and_apply(dialog):
        dialog.btn_reset.click()
        assert window.appearance.size == 24
        dialog.btn_apply.click()
        return dialog.result()

    monkeypatch.setattr(AppearanceDialog, "exec", reset_and_apply)
    window.open_appearance()
    defaults = window.default_appearance()
    assert window.appearance == Appearance(defaults.family, 10, DEFAULT_SCHEME)


def test_appearance_dialog_gets_released_schemes_and_theme(make_window, monkeypatch):
    window = make_window(schemes=["rot", "blau"])
    window.apply_theme(LIGHT)
    seen = []

    def look(dialog):
        count = dialog.cmb_scheme.count()
        seen.append([dialog.cmb_scheme.itemData(i) for i in range(count)])
        seen.append(dialog.frm_preview.styleSheet())
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(AppearanceDialog, "exec", look)
    window.open_appearance()
    keys, preview = seen
    assert keys == ["rot", "blau"]
    assert f"background: {SCHEMES_BY_KEY['rot'].light_background};" in preview


def test_only_released_schemes_can_be_used(make_window):
    window = make_window(schemes=["rot", "blau"])
    assert window.appearance.scheme == "rot"
    window.apply_appearance(appearance(window, 10, "gruen"))
    assert window.appearance.scheme == "rot"
    window.apply_appearance(appearance(window, 10, "blau"))
    assert window.appearance.scheme == "blau"


def test_invalid_scheme_selection_is_rejected(make_window):
    with pytest.raises(ValueError, match="1 bis 4"):
        make_window(schemes=["orange", "blau", "gruen", "rot", "violett"])


def test_background_reaches_window_and_dialogs(window):
    window.apply_appearance(appearance(window, 10, "nachtblau"))
    background = SCHEMES_BY_KEY["nachtblau"].dark_background
    dialog = InputDialog(window.modules[MOD_PERCENT].function("prozent_dazu"), window)
    dialog.show()
    QApplication.processEvents()
    assert dialog.grab().toImage().pixelColor(3, 3) == QColor(background)
    assert window.centralWidget().grab().toImage().pixelColor(3, 3) == QColor(background)
    label = dialog.panel.lbl_parameter
    label.ensurePolished()
    assert label.palette().color(QPalette.ColorRole.WindowText) == QColor("#FFFFFF")
    dialog.close()


def test_light_background_gets_dark_text_in_dialogs(window):
    window.apply_appearance(appearance(window, 10, "waldgruen"))
    window.apply_theme(LIGHT)
    dialog = QMessageBox(window)
    dialog.setText("Hinweis")
    dialog.show()
    QApplication.processEvents()
    assert dialog.grab().toImage().pixelColor(3, 3) == QColor(
        SCHEMES_BY_KEY["waldgruen"].light_background
    )
    label = dialog.findChildren(QLabel)[0]
    label.ensurePolished()
    assert label.palette().color(QPalette.ColorRole.WindowText) == QColor("#000000")
    dialog.close()


def test_theme_switch_keeps_the_scheme_and_shows_its_other_half(window):
    window.apply_appearance(appearance(window, 14, "blau"))
    window.apply_theme(LIGHT)
    window_color = QApplication.palette().color(QPalette.ColorRole.Window)
    assert window.appearance == appearance(window, 14, "blau")
    assert window_color == QColor(SCHEMES_BY_KEY["blau"].light_background)
    window.apply_theme(DARK)
    window_color = QApplication.palette().color(QPalette.ColorRole.Window)
    assert window.appearance.scheme == "blau"
    assert window_color == QColor(SCHEMES_BY_KEY["blau"].dark_background)


def test_invalid_stored_appearance_falls_back(window, make_window):
    window.settings.setValue("font_size", "groß")
    window.settings.setValue("color_scheme", "gibts_nicht")
    window.settings.sync()
    again = make_window()
    assert again.appearance.size == 10
    assert again.appearance.scheme == DEFAULT_SCHEME


def test_old_free_background_setting_is_ignored_and_removed(window, make_window):
    window.settings.setValue("background", "#336699")
    window.settings.sync()
    again = make_window()
    assert QApplication.palette().color(QPalette.ColorRole.Window) == QColor("#000000")
    again.apply_appearance(again.appearance)
    assert again.settings.contains("background") is False


def test_side_calculator_frame_has_the_scheme_accent(window):
    window.apply_appearance(appearance(window, 10, "rot"))
    side = SideCalculatorDialog(window)
    side.show()
    QApplication.processEvents()
    image = side.grab().toImage()
    assert image.pixelColor(0, image.height() // 2) == QColor(
        SCHEMES_BY_KEY["rot"].dark_accent
    )
    side.close()


def test_numpad_dec_frac_key_replaces_square(window):
    assert not hasattr(window, "np_square")
    press(window, "1/8=")
    window.btn_calc_frac_toggle.click()
    assert OBJECT_CHAR in shown_text(window)
    assert history(window)[-1] == ("0,125", "1/8", 1)


def test_fraction_key_enters_a_fraction(window):
    press(window, "3")
    window.btn_calc_fraction.click()
    press(window, "4")
    assert window.input_text == "3/4"
    assert shown_text(window) == OBJECT_CHAR
    press(window, "+1=")
    assert history(window) == [("3/4+1", "1,75", 1)]


def test_fraction_key_needs_a_whole_numerator(window, warnings):
    press(window, "0,5")
    window.btn_calc_fraction.click()
    assert window.input_text == "0,5"
    press(window, "+3=")
    window.btn_calc_fraction.click()
    assert len(warnings) == 2


def test_operator_keys_show_math_signs(window):
    keys = (window.btn_calc_subtract, window.btn_calc_multiply, window.btn_calc_divide)
    assert tuple(key.text() for key in keys) == ("−", "×", "÷")
    press(window, "8-2*3/4")
    assert window.input_text == "8−2×3÷4"
    press(window, "=")
    assert history(window)[0][1] == "6,5"


def test_sign_key_toggles_number(window):
    press(window, "5")
    window.btn_calc_negate.click()
    assert window.input_text == "−5"
    window.btn_calc_negate.click()
    assert window.input_text == "5"


def test_sign_key_after_minus_operator(window):
    press(window, "2-5")
    window.btn_calc_negate.click()
    assert window.input_text == "2−−5"
    press(window, "=")
    assert history(window)[0][1] == "7"


def test_sign_key_before_number(window):
    window.btn_calc_negate.click()
    press(window, "5+1=")
    assert history(window)[0][1] == "-4"


def test_sign_key_after_result(window):
    press(window, "2+3=")
    window.btn_calc_negate.click()
    assert window.input_text == "−Ans"
    press(window, "=")
    assert history(window)[-1][1] == "-5"


def test_sign_key_ignores_closing_bracket(window):
    press(window, "(2)")
    window.btn_calc_negate.click()
    assert window.input_text == "(2)"


def test_old_sign_notation_still_calculates(window):
    window._set_input("(-)5+1")
    press(window, "=")
    assert history(window)[0][1] == "-4"


def test_decimal_fraction_needs_result(window, warnings):
    window.btn_calc_frac_toggle.click()
    assert warnings


def test_decimal_fraction_is_stacked_and_saved(window):
    press(window, "1/8=")
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "0,125 = 1/8"
    assert "1/8" not in shown_text(window)
    assert OBJECT_CHAR in shown_text(window)
    assert history(window)[-1] == ("0,125", "1/8", 1)


def test_decimal_fraction_toggles_back(window):
    press(window, "1/8=")
    window.btn_calc_frac_toggle.click()
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "= 0,125"
    assert len(history(window)) == 2


def test_mixed_number_is_saved(window):
    press(window, "3/2=")
    window.btn_calc_frac_toggle.click()
    assert history(window)[-1][1] == "1 1/2"


def test_negative_fraction_result(window):
    press(window, "0-3/4=")
    window.btn_calc_frac_toggle.click()
    assert history(window)[-1][1] == "-3/4"


def add_entry(window, moment, calculation="1+1", result="2"):
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id, created_on) "
        "VALUES (?, ?, 1, ?);",
        (calculation, result, moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")),
    )
    window.connection.commit()
    window.refresh_list()


def day_index(window, row):
    return window.history_model.index(row, 0)


def entry_index(window, day_row, row):
    return window.history_model.index(row, 0, day_index(window, day_row))


def test_fraction_entry_is_taller_and_painted(window):
    press(window, "1/8=")
    window.btn_calc_frac_toggle.click()
    press(window, "1+1=")
    window.tv_calc_history.grab()
    QApplication.processEvents()
    plain = window.tv_calc_history.visualRect(entry_index(window, 0, 0)).height()
    fraction = window.tv_calc_history.visualRect(entry_index(window, 0, 1)).height()
    assert entry_index(window, 0, 1).data(RESULT_ROLE) == "1/8"
    assert fraction > plain


def test_f20_history_is_grouped_by_day_newest_first(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=3), "3+3", "6")
    add_entry(window, now - timedelta(days=1), "2+2", "4")
    add_entry(window, now, "1+1", "2")
    labels = [day_index(window, row).data() for row in range(3)]
    assert labels[0] == f"Heute, {now:%d.%m.%Y}"
    assert labels[1] == f"Gestern, {now - timedelta(days=1):%d.%m.%Y}"
    assert labels[2].split(",")[0] in WEEKDAYS
    assert day_index(window, 0).data(COUNT_ROLE) == 1
    assert entry_index(window, 1, 0).data() == "2+2"
    assert entry_index(window, 1, 0).data(RESULT_ROLE) == "4"
    assert entry_index(window, 1, 0).data(BRANCH_ROLE) == "Grundrechner"


def test_history_shows_local_time(window):
    now = datetime.now()
    add_entry(window, now)
    assert entry_index(window, 0, 0).data(TIME_ROLE) == f"{now:%H:%M}"


def test_only_newest_day_is_open_by_default(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=2))
    add_entry(window, now)
    assert window.tv_calc_history.isExpanded(day_index(window, 0)) is True
    assert window.tv_calc_history.isExpanded(day_index(window, 1)) is False


def test_click_toggles_day_and_state_survives_refresh(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=2))
    add_entry(window, now)
    window._toggle_day(day_index(window, 1))
    window._toggle_day(day_index(window, 0))
    window.refresh_list()
    assert window.tv_calc_history.isExpanded(day_index(window, 0)) is False
    assert window.tv_calc_history.isExpanded(day_index(window, 1)) is True


def test_click_on_entry_loads_calculation_without_touching_days(window):
    press(window, "2+3=")
    window.on_btn_calc_clear_clicked()
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "2+3"
    assert window.just_calculated is False
    assert window.day_states == {}


def test_real_mouse_click_loads_entry(window):
    press(window, "2+3=")
    window.on_btn_calc_clear_clicked()
    QApplication.processEvents()
    rect = window.tv_calc_history.visualRect(entry_index(window, 0, 0))
    QTest.mouseClick(
        window.tv_calc_history.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=rect.center()
    )
    assert window.input_text == "2+3"


def test_click_on_day_header_toggles(window):
    add_entry(window, datetime.now())
    window._history_clicked(day_index(window, 0))
    assert window.tv_calc_history.isExpanded(day_index(window, 0)) is False


def test_loaded_calculation_can_be_recalculated(window):
    press(window, "2+3=")
    window._history_clicked(entry_index(window, 0, 0))
    press(window, "=")
    assert history(window) == [("2+3", "5", 1), ("2+3", "5", 1)]


def test_loaded_calculation_can_be_extended(window):
    press(window, "2+3=")
    window._history_clicked(entry_index(window, 0, 0))
    press(window, "*2=")
    assert history(window)[-1] == ("2+3×2", "8", 1)


def test_click_replaces_stacked_fraction_display(window):
    press(window, "1/8=")
    window.btn_calc_frac_toggle.click()
    window._history_clicked(entry_index(window, 0, 1))
    assert window.input_text == "1÷8"
    assert window.showing_fraction is False


@pytest.fixture
def picks(window, monkeypatch):
    """
    Ersetzt das Auswahlmenü eines Eintrags: wählt ``picks.index``.

    ``picks.index = EDIT_CHOICE`` wählt „Rechnung bearbeiten“; ``picks.edit_titles``
    merkt sich, ob (und für welche Funktion) das Menü diesen Punkt anbot.
    """
    state = SimpleNamespace(offered=[], index=0, edit_titles=[], hints=[])

    def choose(items, _position, edit_title=None, empty_hint=""):
        state.offered.append([(item.label, item.value) for item in items])
        state.edit_titles.append(edit_title)
        state.hints.append(empty_hint)
        if state.index == EDIT_CHOICE:
            return EDIT_CHOICE
        return None if state.index is None else items[state.index]

    monkeypatch.setattr(window, "choose_item", choose)
    return state


def test_module_result_saves_its_single_values(window, asked):
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    stored = window.connection.execute("SELECT items FROM CALCULATIONS;").fetchone()[0]
    assert json.loads(stored) == [
        ["Vermehrter Grundwert", "238", "238"],
        ["Prozentwert", "38", "38"],
    ]
    labels = [item.label for item in entry_index(window, 0, 0).data(ITEMS_ROLE)]
    assert labels == ["Vermehrter Grundwert", "Prozentwert"]


def test_click_on_module_entry_asks_which_value_and_replaces_typed_number(window, asked, picks):
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    press(window, "5+9")
    picks.index = 1
    window._history_clicked(entry_index(window, 0, 0))
    assert picks.offered == [[("Vermehrter Grundwert", 238), ("Prozentwert", 38)]]
    assert window.input_text == "5+38"
    press(window, "=")
    assert history(window)[-1] == ("5+38", "43", 1)


def test_closing_the_value_menu_changes_nothing(window, asked, picks):
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    press(window, "7")
    picks.index = None
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "7"


def test_negative_value_is_taken_in_brackets(window, picks):
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id, items) VALUES (?, ?, 4, ?);",
        ("Prozentrechnung", "−5", '[["Differenz", "−5", -5]]'),
    )
    window.connection.commit()
    window.refresh_list()
    press(window, "3*")
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "3×(−5)"
    assert picks.offered == []


def test_click_on_primes_entry_takes_the_count(window, asked, picks):
    asked.replies["primzahlen"] = [0, 10]
    function_button(window, MOD_MATHFUNCTIONS, "primzahlen").click()
    window._history_clicked(entry_index(window, 0, 0))
    assert picks.offered == [[("Anzahl", 4)]]
    assert window.input_text == "4"


def test_long_primes_list_is_stored_only_once(window, asked):
    asked.replies["primzahlen"] = [0, 1000]
    function_button(window, MOD_MATHFUNCTIONS, "primzahlen").click()
    stored = window.connection.execute("SELECT items FROM CALCULATIONS;").fetchone()[0]
    assert json.loads(stored) == [["Anzahl", "168", "168"]]


def test_old_entry_without_items_offers_its_plain_number(window):
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id) VALUES (?, ?, 4);",
        ("200 %dazu 19", "238"),
    )
    window.connection.commit()
    window.refresh_list()
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "238"


def test_old_entry_with_text_result_only_shows_hint(window):
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id) VALUES (?, ?, 5);",
        ("Kredit", "Rate 1054,99 €; Schlussrate 1055,00 €"),
    )
    window.connection.commit()
    window.refresh_list()
    press(window, "9")
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "9"
    assert "keinen Zahlenwert" in window.status_bar.currentMessage()


@pytest.mark.parametrize(
    ("result", "expected"),
    [("15,4", 15.4), ("−3", -3), ("-6", -6), ("1,5E+20", 1.5e20), ("3/4", 0.75),
     ("-1 1/2", -1.5), ("1/0", None), ("238 €", None), ("1.024", None), ("", None)],
)
def test_plain_result_reads_only_pure_numbers(result, expected):
    assert Mainwindow._plain_result(result) == (None if expected is None else to_decimal(expected))


def test_answer_is_saved_as_number(window):
    press(window, "2-5=*2=")
    assert history(window)[-1] == ("(-3)×2", "-6", 1)
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "(-3)×2"


def test_history_paints_in_dark_palette_with_closed_days(window):
    now = datetime.now()
    add_entry(window, now - timedelta(days=2))
    add_entry(window, now, "-3/4", "-3/4")
    add_entry(window, now, "1,5", "1 1/2")
    window.tv_calc_history.setPalette(make_palette(PALETTE_DARK))
    assert not window.tv_calc_history.grab().isNull()


def test_history_paints_with_large_font(window):
    add_entry(window, datetime.now())
    window.apply_appearance(appearance(window, 32))
    QApplication.processEvents()
    assert not window.tv_calc_history.grab().isNull()


def test_l60_ten_thousand_entries_stay_fast(window):
    window.connection.executemany(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id) VALUES (?, ?, 1);",
        [(f"{i}+1", str(i + 1)) for i in range(10000)],
    )
    window.connection.commit()
    start = time.perf_counter()
    window.refresh_list()
    window.tv_calc_history.grab()
    assert time.perf_counter() - start < 0.5


def result_table(window):
    table = window.tbl_result
    return [
        (table.item(row, 0).text(), table.item(row, 1).text()) for row in range(table.rowCount())
    ]


def test_long_results_are_shortened_in_the_history_and_paged_in_the_table(window, asked):
    asked.replies["primzahlen"] = [0, 1000000]
    function_button(window, MOD_MATHFUNCTIONS, "primzahlen").click()
    assert len(entry_index(window, 0, 0).data(RESULT_ROLE)) < 310
    assert entry_index(window, 0, 0).data(QtCore.Qt.ItemDataRole.ToolTipRole)
    assert history(window)[0][0] == "Primzahlen von 0 bis 1000000"
    assert window.input_text == "Primzahlen von 0 bis 1000000\n= 78498"
    assert result_table(window) == [("Anzahl", "78498")]
    assert window.last_result == 78498

    assert window.frm_pages.isVisibleTo(window.page_result)
    assert window.page_count() == 157
    assert window.lbl_page.text() == "PRIMZAHLEN · SEITE 1 VON 157 · NR. 1 BIS 500 VON 78.498"
    assert window.te_page.toPlainText().startswith("2, 3, 5, 7, 11")
    assert len(window.te_page.toPlainText().split(", ")) == 500
    assert not window.btn_page_prev.isEnabled()

    window.btn_page_next.click()
    assert window.te_page.toPlainText().startswith("3581, ")
    window.btn_page_last.click()
    assert window.lbl_page.text().endswith("NR. 78.001 BIS 78.498 VON 78.498")
    assert window.te_page.toPlainText().endswith("999979, 999983")
    assert not window.btn_page_next.isEnabled()
    window.btn_page_first.click()
    assert window.page_index == 0

    pages = [window.show_page(index) or window.te_page.toPlainText() for index in range(157)]
    assert len(", ".join(pages).split(", ")) == 78498


def test_short_prime_lists_stay_in_the_table_without_pages(window, asked):
    asked.replies["primzahlen"] = [0, 100]
    function_button(window, MOD_MATHFUNCTIONS, "primzahlen").click()
    assert window.frm_pages.isHidden()
    assert result_table(window)[1][1].endswith("89, 97")


def test_result_with_several_values_shows_a_table_instead_of_the_keypad(window, asked):
    asked.replies["primzahlen"] = [10, 30]
    function_button(window, MOD_MATHFUNCTIONS, "primzahlen").click()
    assert window.stk_calc.currentWidget() is window.page_result
    assert window.lbl_result_title.text() == "PRIMZAHLEN"
    assert result_table(window) == [("Anzahl", "6"), ("Primzahlen", "11, 13, 17, 19, 23, 29")]
    assert window.input_text.endswith("\n= 6")
    window.btn_result_back.click()
    assert window.stk_calc.currentWidget() is window.page_keypad


def test_typing_after_a_table_result_brings_back_the_keypad(window, asked):
    asked.replies["primzahlen"] = [10, 30]
    function_button(window, MOD_MATHFUNCTIONS, "primzahlen").click()
    press(window, "+1=")
    assert window.stk_calc.currentWidget() is window.page_keypad
    assert history(window)[-1] == ("6+1", "7", 1)


def test_result_with_one_value_stays_in_the_display(window, asked):
    asked.replies["fakultaet"] = [5]
    function_button(window, MOD_MATHFUNCTIONS, "fakultaet").click()
    assert window.stk_calc.currentWidget() is window.page_keypad
    assert window.input_text.endswith("\n= 120")


def test_f40_clear_history_asks_first(window, monkeypatch):
    press(window, "1+1=")
    asked = []

    def answer(reply):
        def confirm(_parent, _title, text, accept_text):
            asked.append((text, accept_text))
            return reply

        return confirm

    monkeypatch.setattr(history_column, "confirm", answer(False))
    window.act_clear_history.trigger()
    assert len(history(window)) == 1
    monkeypatch.setattr(history_column, "confirm", answer(True))
    window.act_clear_history.trigger()
    assert history(window) == []
    assert asked[0][1] == "Löschen"


def test_confirm_has_german_buttons(app, monkeypatch):
    seen = []

    def run(box):
        seen.extend(button.text() for button in box.buttons())
        box.buttons()[0].click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", run)
    assert history_column.confirm(None, "Titel", "Frage?", "Löschen") in (True, False)
    assert sorted(seen) == ["Abbrechen", "Löschen"]


def test_file_menu_has_clear_and_quit(window):
    texts = [action.text() for action in window.menu_file.actions()]
    assert texts[0] == "Neue Berechnung"
    assert "Ergebnisliste löschen …" in texts
    assert texts[-1] == "Beenden"


def test_closing_closes_the_database_without_asking(window):
    press(window, "1+1=")
    window.act_quit.trigger()
    assert window.connection is None


def test_existing_branch_ids_are_reused(window, asked):
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    press(window, "1+1=")
    assert [entry[2] for entry in history(window)] == [4, 1]
    rows = window.connection.execute("SELECT COUNT(*) FROM REF_BRANCHES;").fetchone()
    assert rows == (7,)


def test_new_module_gets_its_branch_name_on_first_use(make_window, asked):
    module = all_branch_modules()[MOD_PERCENT]
    module.history_name = "Neues Modul"
    window = make_window({"mod_neu": module})
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, "mod_neu", "prozent_dazu").click()
    function_button(window, "mod_neu", "prozent_dazu").click()
    assert entry_index(window, 0, 0).data(BRANCH_ROLE) == "Neues Modul"
    assert [entry[2] for entry in history(window)] == [8, 8]
    rows = window.connection.execute("SELECT ID FROM REF_BRANCHES WHERE BRANCH = 'Neues Modul';")
    assert rows.fetchall() == [(8,)]


def test_entry_with_unknown_branch_stays_visible(window):
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id) VALUES ('7*6', '42', 99);"
    )
    window.refresh_list()
    assert entry_index(window, 0, 0).data() == "7*6"
    assert entry_index(window, 0, 0).data(BRANCH_ROLE) == "Unbekannt"


def chart_with(app, history):
    chart = SeriesChart()
    chart.resize(460, 300)
    if history:
        chart.set_series(Series("SAP.DE", tuple(history), "€"))
    chart.show()
    app.processEvents()
    return chart


def test_chart_paints_empty_state(app):
    assert not chart_with(app, []).grab().isNull()


def test_chart_clear_returns_to_empty_state(app):
    chart = chart_with(app, CHART_HISTORY)
    chart.clear()
    assert chart.history == []
    assert chart.accessibleDescription() == ""
    assert not chart.grab().isNull()


def test_chart_ticks_are_clean_and_enclose_prices(app):
    ticks = chart_with(app, CHART_HISTORY).ticks()
    assert ticks[0] <= 180 and ticks[-1] >= CHART_HISTORY[-1][1]
    assert all(tick % 5 == 0 for tick in ticks)


def test_chart_handles_flat_prices(app):
    flat = [(date(2026, 8, 20) + timedelta(days=i), 200.0) for i in range(5)]
    chart = chart_with(app, flat)
    assert len(chart.ticks()) >= 2
    assert not chart.grab().isNull()


def test_chart_handles_small_prices(app):
    small = [(date(2026, 8, 20) + timedelta(days=i), 0.5 + i * 0.01) for i in range(5)]
    assert not chart_with(app, small).grab().isNull()


def test_chart_hover_snaps_to_nearest_day_and_clears(app):
    chart = chart_with(app, CHART_HISTORY)
    QTest.mouseMove(chart, QPoint(200, 150))
    app.processEvents()
    assert chart.hover_index is not None
    assert not chart.grab().isNull()
    chart.leaveEvent(None)
    assert chart.hover_index is None


def test_chart_hover_tooltip_flips_at_right_edge(app):
    chart = chart_with(app, CHART_HISTORY)
    chart.hover_index = len(CHART_HISTORY) - 1
    assert not chart.grab().isNull()


def test_chart_ignores_mouse_without_data(app):
    chart = chart_with(app, [])
    QTest.mouseMove(chart, QPoint(50, 50))
    app.processEvents()
    assert chart.hover_index is None


def test_chart_paints_dark(app):
    chart = chart_with(app, CHART_HISTORY)
    chart.setPalette(make_palette(PALETTE_DARK))
    assert not chart.grab().isNull()


def test_chart_paints_in_a_low_area(app):
    chart = chart_with(app, CHART_HISTORY)
    chart.resize(460, 110)
    app.processEvents()
    assert not chart.grab().isNull()


def test_new_calculation_does_not_rebuild_history(window, monkeypatch):
    monkeypatch.setattr(window, "refresh_list", lambda: pytest.fail("rebuild"))
    press(window, "2+3=")
    press(window, "*2=")
    assert day_index(window, 0).data(COUNT_ROLE) == 2
    assert entry_index(window, 0, 0).data() == "5×2"
    assert entry_index(window, 0, 1).data() == "2+3"
    assert entry_index(window, 0, 0).data(BRANCH_ROLE) == "Grundrechner"
    assert "2" in window.status_calc_count.text()


def test_first_calculation_of_a_new_day_gets_own_group(window):
    add_entry(window, datetime.now() - timedelta(days=2))
    press(window, "2+3=")
    assert window.history_model.rowCount() == 2
    assert day_index(window, 0).data().startswith("Heute")
    assert window.tv_calc_history.isExpanded(day_index(window, 0)) is True
    assert window.tv_calc_history.isExpanded(day_index(window, 1)) is False


def test_closed_today_stays_closed_on_new_group(window):
    window.day_states[datetime.now().strftime("%Y-%m-%d")] = False
    press(window, "2+3=")
    assert window.tv_calc_history.isExpanded(day_index(window, 0)) is False


def test_unexpected_error_is_reported_without_crash(window):
    window._report_unexpected_error(ValueError, ValueError("x"), None)
    assert "ValueError: x" in window.status_bar.currentMessage()


def test_dec_frac_key_turns_number_into_fraction(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "8/1"


def test_calculation_continues_with_fraction(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    press(window, "+2=")
    assert history(window)[0] == ("8/1+2", "10", 1)


def test_dec_frac_key_reduces_decimal_and_converts_back(window):
    press(window, "0,125")
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "1/8"
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "0,125"


def test_dec_frac_key_changes_only_the_last_number(window):
    press(window, "2+8")
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "2+8/1"


def test_fraction_counts_as_one_number_after_division(window):
    press(window, "3/0,125")
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "3÷1/8"
    press(window, "=")
    assert history(window)[0][1] == "24"


def test_sign_key_applies_to_whole_fraction(window):
    press(window, "0,5")
    window.btn_calc_frac_toggle.click()
    window.btn_calc_negate.click()
    assert window.input_text == "−1/2"
    press(window, "=")
    assert history(window)[0][1] == "-0,5"


def test_dec_frac_key_without_number_warns(window, warnings):
    press(window, "2+")
    window.btn_calc_frac_toggle.click()
    assert warnings
    assert window.input_text == "2+"


def test_dec_frac_key_rejects_zero_denominator(window, warnings):
    window._set_input("1/0")
    window.btn_calc_frac_toggle.click()
    assert warnings


def test_dec_frac_key_converts_answer(window):
    press(window, "1/8=+")
    window.btn_calc_ans.click()
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "Ans+1/8"
    press(window, "=")
    assert history(window)[-1][1] == "0,25"


def test_dec_frac_key_needs_answer_for_ans(window, warnings):
    window.btn_calc_ans.click()
    window.btn_calc_frac_toggle.click()
    assert warnings


def test_dec_frac_key_converts_negative_answer(window):
    press(window, "2-5=+")
    window.btn_calc_ans.click()
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "Ans+−3/1"


def test_fraction_is_drawn_stacked_while_typing(window):
    press(window, "2+8")
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "2+8/1"
    assert shown_text(window) == f"2+{OBJECT_CHAR}"


def test_stacked_fraction_stays_functional(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    press(window, "+2=")
    assert history(window)[0] == ("8/1+2", "10", 1)
    assert OBJECT_CHAR in shown_text(window)
    assert window.input_text == "8/1+2\n= 10"


def test_digits_extend_stacked_denominator(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    press(window, "5")
    assert window.input_text == "8/15"
    assert shown_text(window) == OBJECT_CHAR


def test_back_key_edits_stacked_fraction(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    window.btn_calc_backspace.click()
    assert window.input_text == "8/"
    assert shown_text(window) == OBJECT_CHAR
    window.btn_calc_backspace.click()
    assert window.input_text == "8"
    assert shown_text(window) == "8"


def test_mixed_number_result_is_stacked(window):
    press(window, "3/2=")
    window.btn_calc_frac_toggle.click()
    assert window.input_text == "1,5 = 1 1/2"
    assert shown_text(window) == f"1,5 = 1 {OBJECT_CHAR}"


def test_operator_after_stacked_result_continues(window):
    press(window, "1/8=")
    window.btn_calc_frac_toggle.click()
    press(window, "+1=")
    assert history(window)[-1] == ("0,125+1", "1,125", 1)


def test_theme_change_keeps_stacked_fraction(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    window.apply_theme(LIGHT)
    assert window.input_text == "8/1"
    assert shown_text(window) == OBJECT_CHAR
    assert not window.te_calc_display.grab().isNull()


def test_clicked_history_entry_is_stacked_again(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    press(window, "+2=")
    window.on_btn_calc_clear_clicked()
    window._history_clicked(entry_index(window, 0, 0))
    assert window.input_text == "8/1+2"
    assert shown_text(window) == f"{OBJECT_CHAR}+2"


def test_history_calculation_with_fraction_is_taller(window):
    press(window, "8")
    window.btn_calc_frac_toggle.click()
    press(window, "+2=")
    window.on_btn_calc_clear_clicked()
    press(window, "1+1=")
    window.tv_calc_history.grab()
    QApplication.processEvents()
    plain = window.tv_calc_history.visualRect(entry_index(window, 0, 0)).height()
    with_fraction = window.tv_calc_history.visualRect(entry_index(window, 0, 1)).height()
    assert with_fraction > plain


def test_stacked_fraction_image_is_not_scaled_and_has_a_bar(window):
    font = window._fraction_font(40)
    image_format = window._fraction_image("1", "8", font, QColor("#FF9F0A"))
    document = window.te_calc_display.document()
    image = document.resource(
        QTextDocument.ResourceType.ImageResource.value, QtCore.QUrl(image_format.name())
    )
    ratio = window.te_calc_display.devicePixelRatioF()
    assert image.width() / ratio == image_format.width()
    assert image.height() / ratio == image_format.height()
    middle = QFontMetrics(font).height() + 2
    assert image.pixelColor(5, int(middle * ratio)).alpha() > 0


def base_color(widget):
    return widget.palette().color(QPalette.ColorRole.Base)


def test_retro_stylesheet_and_display_font_are_loaded(window):
    assert "te_calc_display" in window.styleSheet()
    rules = re.sub(r"/\*.*?\*/", "", window.styleSheet(), flags=re.S)
    assert "@" not in re.sub(r'"[^"]*"', "", rules)
    assert "DSEG7 Classic" in QFontDatabase.families()
    assert window.te_calc_display.font().family() == "DSEG7 Classic"


def test_theme_starts_dark(window):
    assert window.property("theme") == DARK
    assert window.btn_view_theme.isChecked() is False
    assert window.act_view_light.isChecked() is False
    assert base_color(QApplication) == QColor(PALETTE_DARK[QPalette.ColorRole.Base])
    assert window.appearance.scheme == DEFAULT_SCHEME


def test_theme_button_switches_to_light_and_is_remembered(window, make_window):
    dark_display = base_color(window.te_calc_display)
    window.btn_view_theme.click()
    assert window.property("theme") == LIGHT
    assert window.act_view_light.isChecked() is True
    assert base_color(QApplication) == QColor(PALETTE_LIGHT[QPalette.ColorRole.Base])
    assert base_color(window.te_calc_display) != dark_display
    again = make_window()
    assert again.property("theme") == LIGHT
    assert again.appearance.scheme == DEFAULT_SCHEME


def test_theme_menu_entry_follows_the_button(window):
    window.act_view_light.trigger()
    assert window.btn_view_theme.isChecked() is True
    window.act_view_light.trigger()
    assert window.property("theme") == DARK
    assert window.btn_view_theme.isChecked() is False


def activate(window):
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)


def test_keyboard_types_into_the_calculator(window):
    activate(window)
    QTest.keyClicks(window, "1000+3")
    QTest.keyClick(window, QtCore.Qt.Key.Key_Return)
    assert history(window) == [("1000+3", "1003", 1)]


def test_keypad_enter_calculates(window):
    activate(window)
    QTest.keyClicks(window, "2*4")
    QTest.keyClick(window, QtCore.Qt.Key.Key_Enter, QtCore.Qt.KeyboardModifier.KeypadModifier)
    assert history(window) == [("2×4", "8", 1)]


def test_escape_clears_the_input(window):
    activate(window)
    QTest.keyClicks(window, "12")
    QTest.keyClick(window, QtCore.Qt.Key.Key_Escape)
    assert window.input_text == ""


def resize(window, width, height):
    window.showNormal()
    window.resize(width, height)
    for _ in range(3):
        QApplication.processEvents()


def test_keys_grow_with_the_window_and_stay_round(window):
    resize(window, 1100, 740)
    small = window.key_size
    resize(window, 1900, 1050)
    large = window.key_size
    assert KEY_MIN <= small < large <= KEY_MAX
    assert window.btn_calc_7.size() == QSize(large, large)
    assert f"border-radius: {large // 2}px" in window.frm_calc_body.styleSheet()


def test_window_can_shrink_again_after_growing(window):
    resize(window, 1900, 1050)
    resize(window, 1100, 740)
    assert window.width() == 1100
    assert window.btn_calc_7.width() == window.btn_calc_7.height() == window.key_size


def test_key_size_is_limited_like_clamp(window):
    resize(window, 3800, 2600)
    assert window.key_size == KEY_MAX


def test_module_switch_wraps_with_large_font(window):
    resize(window, 1366, 768)
    single_row = window.module_switch.height()
    window.apply_appearance(appearance(window, 32))
    resize(window, 1366, 768)
    assert window.module_switch.height() > single_row
    for button in window.module_switch.buttons:
        assert button.geometry().right() < window.module_switch.width()


def block_fonts(window):
    fonts = []
    block = window.te_calc_display.document().begin()
    while block.isValid():
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
        fonts.append((block.text(), cursor.charFormat().font()))
        block = block.next()
    return fonts


def test_expression_is_shown_small_above_the_result(window):
    press(window, "2+3=")
    (expression, small), (result, big) = block_fonts(window)
    assert (expression, result) == ("2+3", "5")
    assert small.pixelSize() < big.pixelSize()


def test_symbols_are_drawn_in_a_readable_font(window):
    press(window, "5")
    window.btn_calc_ans.click()
    cursor = QTextCursor(window.te_calc_display.document())
    families = []
    for position in (1, 2):
        cursor.setPosition(position)
        families.append(cursor.charFormat().font().family())
    assert families[0] == SEGMENT_FAMILY
    assert families[1] != SEGMENT_FAMILY


def test_long_input_shrinks_instead_of_overflowing(window):
    resize(window, 1100, 740)
    press(window, "1")
    first = block_fonts(window)[-1][1].pixelSize()
    press(window, "8" * 30)
    assert block_fonts(window)[-1][1].pixelSize() < first
    display = window.te_calc_display
    assert display.document().size().height() <= display.viewport().height()


def test_long_module_result_keeps_the_result_visible(window, asked):
    resize(window, 1100, 740)
    asked.replies["ratenkredit_laufzeit"] = [12000, 10, 12]
    function_button(window, MOD_CREDIT, "ratenkredit_laufzeit").click()
    for _ in range(3):
        QApplication.processEvents()
    display = window.te_calc_display
    scroll = display.verticalScrollBar()
    assert scroll.value() == scroll.maximum()
    assert window.input_text.endswith("\n= 1054,99 €")
    assert history(window)[0][2] == 5


def test_calculator_has_no_brand_label(window):
    assert not hasattr(window, "lbl_calc_brand")


def test_spin_box_arrows_use_bundled_icons(window):
    paths = re.findall(r'url\("([^"]+)"\)', window.styleSheet())
    assert any("chevron-up" in path for path in paths)
    assert all(Path(path).is_file() for path in paths)


def test_dropdown_arrow_uses_bundled_icon_not_qt_resource(window):
    """Qt-interne Bilder (:/qt-project.org/…) fehlen je nach Qt-Version, z. B. in 6.9."""
    style = window.styleSheet()
    assert ":/qt-project.org" not in style
    arrow = re.search(r'QComboBox::down-arrow \{ image: url\("([^"]+)"\)', style)
    assert arrow is not None
    assert Path(arrow.group(1)).is_file()


def test_ans_works_with_very_small_results(window):
    press(window, "1/10000000000=")
    press(window, "*2=")
    assert window.last_result == Decimal("2E-10")
    assert history(window)[-1][1] == "2E-10"


def test_repeated_fraction_toggle_saves_only_once(window):
    press(window, "1/8=")
    for _ in range(4):
        window.btn_calc_frac_toggle.click()
    assert history(window) == [("1÷8", "0,125", 1), ("0,125", "1/8", 1)]


def start(window, module, function):
    window.start_function(module, window.modules[module].function(function))
    return window.input_panel


def test_function_input_replaces_the_keypad_and_hides_the_display(window):
    press(window, "7")
    panel = start(window, MOD_PERCENT, "prozent_dazu")
    assert window.stk_calc.currentWidget() is panel
    assert window.te_calc_display.isHidden()
    assert panel.is_active()
    assert panel.lbl_title.text() == "% dazu"
    assert window.input_text == "7"

    for text in ("200", "19"):
        panel.type_text(text)
        panel.confirm()
    assert window.stk_calc.currentWidget() is window.page_result
    assert not window.te_calc_display.isHidden()
    assert history(window) == [("% dazu: Grundwert 200, Prozentsatz 19 %", "238", 4)]
    assert window.input_text.endswith("\n= 238")
    assert result_table(window) == [("Vermehrter Grundwert", "238"), ("Prozentwert", "38")]


def test_panel_keys_are_round_with_five_parameters(window):
    window.resize(1366, 768)
    panel = start(window, MOD_IT, "videodateigroesse")
    for text in ("24", "1920", "1080", "25"):
        panel.type_text(text)
        panel.confirm()
    for _ in range(5):
        QApplication.processEvents()
    assert panel.lst_values.count() == 4
    for button in (*panel.digit_keys.values(), panel.btn_ok):
        assert button.radius == min(button.width(), button.height()) // 2


def test_cancel_in_the_panel_returns_to_the_keypad(window):
    panel = start(window, MOD_PERCENT, "prozent_dazu")
    panel.type_text("200")
    panel.confirm()
    assert window.te_calc_display.isHidden()
    panel.btn_cancel.click()
    assert not window.te_calc_display.isHidden()
    assert window.stk_calc.currentWidget() is window.page_keypad
    assert window.pending_function is None
    assert history(window) == []
    assert "abgebrochen" in window.status_bar.currentMessage()


def test_starting_another_function_replaces_the_running_input(window):
    panel = start(window, MOD_PERCENT, "prozent_dazu")
    panel.type_text("200")
    panel.confirm()
    start(window, MOD_MATHFUNCTIONS, "fakultaet")
    assert panel.values() == []
    panel.type_text("5")
    panel.confirm()
    assert history(window) == [("Fakultät: 5!", "120", 7)]
    assert window.stk_calc.currentWidget() is window.page_keypad


def test_keyboard_goes_to_the_panel_while_input_runs(window):
    activate(window)
    press(window, "9")
    panel = start(window, MOD_MATHFUNCTIONS, "fakultaet")
    window.setFocus()
    QTest.keyClicks(window, "5+")
    assert panel.le_value.text() == "5"
    assert window.input_text == "9"
    QTest.keyClick(window, QtCore.Qt.Key.Key_Return)
    assert history(window) == [("Fakultät: 5!", "120", 7)]
    QTest.keyClicks(window, "+1")
    QTest.keyClick(window, QtCore.Qt.Key.Key_Return)
    assert history(window)[-1] == ("120+1", "121", 1)


def test_escape_cancels_the_running_input(window):
    activate(window)
    panel = start(window, MOD_MATHFUNCTIONS, "fakultaet")
    QTest.keyClick(window, QtCore.Qt.Key.Key_Escape)
    assert not panel.is_active()
    assert window.stk_calc.currentWidget() is window.page_keypad


def test_history_value_goes_into_the_running_input(window):
    press(window, "2+3=")
    panel = start(window, MOD_PERCENT, "prozent_dazu")
    window._history_clicked(entry_index(window, 0, 0))
    assert panel.le_value.text() == "5"
    assert panel.values() == []
    assert window.input_text == "2+3\n= 5"
    panel.confirm()
    assert panel.values() == [5]


def test_history_entry_with_several_values_asks_during_input(window, picks):
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id, items) VALUES (?, ?, 5, ?);",
        (
            "Ratenkredit",
            "Rate 1054,99 €; Zinsen gesamt 659,89 €",
            '[["Rate", "1054,99 €", 1054.99], ["Zinsen gesamt", "659,89 €", 659.89]]',
        ),
    )
    window.connection.commit()
    window.refresh_list()
    panel = start(window, MOD_PERCENT, "prozent_dazu")
    picks.index = 1
    window._history_clicked(entry_index(window, 0, 0))
    assert picks.offered == [[("Rate", Decimal("1054.99")), ("Zinsen gesamt", Decimal("659.89"))]]
    assert panel.le_value.text() == "659,89"
    assert panel.values() == []


def test_history_value_that_does_not_fit_is_not_taken(window):
    press(window, "2,5=")
    panel = start(window, MOD_CREDIT, "ratenkredit_laufzeit")
    for text in ("12000", "10"):
        panel.type_text(text)
        panel.confirm()
    window._history_clicked(entry_index(window, 0, 0))
    assert panel.le_value.text() == ""
    assert "lässt sich nicht übernehmen" in panel.lbl_error.text()


def test_history_click_during_a_choice_shows_hint(window):
    press(window, "2+3=")
    panel = start(window, MOD_FINANCE, "waehrung")
    window._history_clicked(entry_index(window, 0, 0))
    assert "ist eine Auswahl" in panel.lbl_error.text()
    assert panel.values() == []


def test_currencies_are_chosen_from_a_dropdown(window):
    panel = start(window, MOD_FINANCE, "waehrung")
    assert not panel.frm_select.isHidden()
    assert panel.cmb_choice.count() == len(
        window.modules[MOD_FINANCE].function("waehrung").parameters[0].choices
    )
    assert panel.grd_choices.isHidden()


def test_grades_are_entered_as_a_list(make_window):
    window = make_window({MOD_GRADES: all_branch_modules()[MOD_GRADES]})
    panel = start(window, MOD_GRADES, "notenauswertung")
    panel.type_text("1,2,2,3")
    assert panel.le_value.text() == "1, 2, 2, 3"
    panel.btn_done.click()
    assert history(window)[0][0] == "Notenauswertung (Noten): 1; 2; 2; 3"
    assert window.stk_calc.currentWidget() is window.page_result


def test_column_widths_are_saved_and_restored(window, make_window):
    window.showNormal()
    window.resize(1500, 900)
    for _ in range(3):
        QApplication.processEvents()
    total = sum(window.spl_main.sizes())
    window.spl_main.setSizes([total - 700, 350, 350])
    QApplication.processEvents()
    wanted = window.spl_main.sizes()
    window.spl_main.splitterMoved.emit(0, 1)
    again = make_window()
    again.showNormal()
    again.resize(1500, 900)
    for _ in range(3):
        QApplication.processEvents()
    assert again.spl_main.sizes() == wanted


def test_calculator_column_is_never_wider_than_its_keys(window):
    resize(window, 1500, 900)
    sizes = window.spl_main.sizes()
    window.spl_main.setSizes([sizes[0] - 400, sizes[1] + 400, sizes[2]])
    for _ in range(3):
        QApplication.processEvents()
    assert window.frm_calc_body.width() <= window.frm_calc_body.maximumWidth()
    assert window.btn_calc_7.width() == window.key_size


def test_input_keys_are_as_large_as_calculator_keys(window):
    resize(window, 1900, 1050)
    function = window.modules[MOD_CREDIT].function("ratenkredit_laufzeit")
    window.start_function(MOD_CREDIT, function)
    for _ in range(5):
        QApplication.processEvents()
    key = window.key_size
    assert key is not None and key > KEY_MIN
    panel = window.input_panel
    assert panel.key_size is not None and panel.key_size[0] == key
    for button in (*panel.digit_keys.values(), panel.btn_ok, panel.btn_key_clear):
        if button is panel.digit_keys["0"]:
            continue
        assert (button.width(), button.height()) == (key, key), button.objectName()
    assert panel.digit_keys["0"].height() == key
    window.input_panel.cancel()


def test_weiter_fits_its_round_key_with_large_font(window):
    current = window.appearance
    window.apply_appearance(Appearance(current.family, 32, current.scheme))
    function = window.modules[MOD_CREDIT].function("ratenkredit_laufzeit")
    window.start_function(MOD_CREDIT, function)
    for _ in range(5):
        QApplication.processEvents()
    ok = window.input_panel.btn_ok
    assert ok.width() == ok.height() == window.key_size
    assert ok.fontMetrics().horizontalAdvance(ok.text()) < ok.width()
    window.input_panel.cancel()


def test_narrow_calculator_column_gets_smaller_keys(window):
    resize(window, 1900, 1050)
    large = window.key_size
    sizes = window.spl_main.sizes()
    window.spl_main.setSizes([sizes[0] + sizes[1] - 300, 300, sizes[2]])
    for _ in range(3):
        QApplication.processEvents()
    assert KEY_MIN <= window.key_size < large
    assert window.btn_calc_7.width() == window.key_size


def settle(times=5):
    for _ in range(times):
        QApplication.processEvents()


def test_history_starts_locked_and_keeps_new_calculations(make_window):
    window = make_window(locked=True)
    assert window.history_locked()
    assert not window.history_lock.isHidden()
    assert window.tv_calc_history.isHidden()
    assert not window.act_clear_history.isEnabled()
    assert window.status_calc_count.text() == "Ergebnisliste gesperrt"

    press(window, "1+1=")
    assert window.input_text.endswith("= 2")
    assert window.status_calc_count.text() == (
        "Ergebnisliste gesperrt · 1 neue Berechnung vorgemerkt"
    )
    assert window.history_model.rowCount() == 0

    window.history_lock.le_password.setText("geheim")
    window.history_lock.le_password_confirm.setText("geheim")
    assert window.history_lock.submit()
    assert not window.history_locked()
    assert window.history_lock.isHidden()
    assert not window.tv_calc_history.isHidden()
    assert window.act_clear_history.isEnabled()
    assert history(window) == [("1+1", "2", 1)]
    assert window.pending_entries == []
    window.connection.close()


def test_password_cannot_be_changed(window):
    menus = [action.text() for action in window.menubar.actions()]
    assert "Einstellungen" not in menus
    assert not hasattr(window, "change_password")


def test_calculator_is_the_left_column(window):
    splitter = window.spl_main
    assert splitter.indexOf(window.frm_calc_body) == 1
    assert splitter.indexOf(window.wdg_modules) == 2
    assert splitter.indexOf(window.wdg_history) == 3
    settle()
    assert window.frm_calc_body.x() < window.wdg_modules.x() < window.wdg_history.x()


def test_calculator_collapses_and_expands(window):
    press(window, "7")
    window.btn_calc_collapse.click()
    settle()
    assert window.frm_calc_body.isHidden()
    assert not window.frm_calc_collapsed.isHidden()
    assert window.frm_calc_collapsed.width() < 100
    assert not any(shortcut.isEnabled() for shortcut in window.key_shortcuts)
    assert str(window.settings.value(mainwindow.SETTING_CALC_COLLAPSED)).lower() == "true"

    window.btn_calc_expand.click()
    settle()
    assert not window.frm_calc_body.isHidden()
    assert window.frm_calc_collapsed.isHidden()
    assert all(shortcut.isEnabled() for shortcut in window.key_shortcuts)
    assert window.input_text == "7"


def test_starting_a_function_expands_the_calculator(window):
    window.set_calculator_collapsed(True)
    panel = start(window, MOD_PERCENT, "prozent_dazu")
    assert not window.frm_calc_body.isHidden()
    assert window.stk_calc.currentWidget() is panel
    assert not window.set_calculator_collapsed(True)
    assert not window.frm_calc_body.isHidden()
    assert "nicht einklappen" in window.status_bar.currentMessage()


def test_collapsed_state_is_remembered(make_window):
    first = make_window()
    first.set_calculator_collapsed(True)
    second = make_window()
    assert second.calculator_collapsed
    assert second.frm_calc_body.isHidden()


def type_and_confirm(panel, *texts):
    for text in texts:
        panel.type_text(text)
        panel.confirm()


def percent_entry(window):
    panel = start(window, MOD_PERCENT, "prozent_dazu")
    type_and_confirm(panel, "200", "19")
    assert history(window)[-1][1].startswith("238")
    return panel


def test_module_result_saves_its_inputs(window, asked):
    asked.replies["prozent_dazu"] = [200, 19]
    function_button(window, MOD_PERCENT, "prozent_dazu").click()
    stored = window.connection.execute("SELECT inputs FROM CALCULATIONS;").fetchone()[0]
    assert json.loads(stored) == {
        "module": MOD_PERCENT,
        "function": "prozent_dazu",
        "mode": None,
        "values": ["200", "19"],
    }
    assert entry_index(window, 0, 0).data(INPUTS_ROLE) == CalculationInputs(
        MOD_PERCENT, "prozent_dazu", None, (Decimal(200), Decimal(19))
    )


def test_basic_calculation_saves_no_inputs(window):
    press(window, "2+3=")
    assert window.connection.execute("SELECT inputs FROM CALCULATIONS;").fetchone() == (None,)
    assert entry_index(window, 0, 0).data(INPUTS_ROLE) is None


def test_grades_save_their_mode(make_window, asked):
    window = make_window({MOD_GRADES: all_branch_modules()[MOD_GRADES]})
    window.module_pages[MOD_GRADES].mode_buttons[POINTS].click()
    asked.replies["notenauswertung"] = [10, 11, 12]
    function_button(window, MOD_GRADES, "notenauswertung").click()
    window.module_pages[MOD_GRADES].mode_buttons[GRADES].click()
    inputs = entry_index(window, 0, 0).data(INPUTS_ROLE)
    assert inputs.mode == POINTS
    assert inputs.values == (10, 11, 12)


def test_module_entry_offers_editing_the_whole_calculation(window, picks):
    percent_entry(window)
    picks.index = None
    window._history_clicked(entry_index(window, 0, 0))
    assert picks.edit_titles == ["% dazu"]
    assert picks.offered == [[("Vermehrter Grundwert", 238), ("Prozentwert", 38)]]
    assert not window.input_panel.is_active()
    assert window.stk_calc.currentWidget() is window.page_result


def test_edit_jumps_into_the_module_with_the_values_in_the_fields(window, picks):
    percent_entry(window)
    window.stk_modules.setCurrentWidget(window.module_pages[MOD_CREDIT])
    picks.index = EDIT_CHOICE
    window._history_clicked(entry_index(window, 0, 0))
    panel = window.input_panel
    assert panel.is_active()
    assert window.stk_calc.currentWidget() is panel
    assert window.stk_modules.currentWidget() is window.module_pages[MOD_PERCENT]
    assert panel.lbl_title.text() == "% dazu"
    assert panel.values() == []
    assert panel.le_value.text() == "200"
    panel.confirm()
    assert panel.le_value.text() == "19"
    panel.le_value.clear()
    panel.type_text("10")
    panel.confirm()
    assert not panel.is_active()
    assert history(window)[-1][1].startswith("220")
    assert entry_index(window, 0, 0).data(INPUTS_ROLE).values == (200, 10)


def test_edit_replaces_a_running_input(window, picks):
    percent_entry(window)
    panel = start(window, MOD_CREDIT, "ratenkredit_laufzeit")
    type_and_confirm(panel, "12000")
    picks.index = EDIT_CHOICE
    window._history_clicked(entry_index(window, 0, 0))
    assert panel.lbl_title.text() == "% dazu"
    assert panel.values() == []
    assert panel.le_value.text() == "200"


def test_value_from_the_edit_menu_goes_into_the_running_input(window, picks):
    percent_entry(window)
    panel = start(window, MOD_CREDIT, "ratenkredit_laufzeit")
    picks.index = 0
    window._history_clicked(entry_index(window, 0, 0))
    assert picks.edit_titles == ["% dazu"]
    assert panel.lbl_title.text() != "% dazu"
    assert panel.le_value.text() == "238"
    assert panel.values() == []


def test_value_from_the_edit_menu_goes_into_the_calculator(window, picks):
    percent_entry(window)
    picks.index = 1
    window._history_clicked(entry_index(window, 0, 0))
    QTest.keyClick(window, QtCore.Qt.Key.Key_Return)
    assert window.input_text.startswith("38")


def test_during_a_choice_only_editing_is_offered(window, picks):
    percent_entry(window)
    panel = start(window, MOD_FINANCE, "waehrung")
    picks.index = None
    window._history_clicked(entry_index(window, 0, 0))
    assert picks.offered == [[]]
    assert picks.hints == [NO_NUMBER_HINT]
    assert picks.edit_titles == ["% dazu"]
    assert panel.values() == []


def test_edit_passes_the_stored_values_as_proposals(window, asked):
    source = mod_finance.CURRENCIES.index("USD")
    goal = mod_finance.CURRENCIES.index("JPY")
    inputs = CalculationInputs(MOD_FINANCE, "waehrung", None, (Decimal(source), Decimal(goal)))
    assert window.edit_calculation(inputs) is False
    assert asked.calls[-1].proposals == [source, goal]


def test_edit_preselects_former_choice_in_the_dropdown(window):
    source = mod_finance.CURRENCIES.index("USD")
    inputs = CalculationInputs(
        MOD_FINANCE, "waehrung", None, (Decimal(source), Decimal(0), Decimal(100))
    )
    assert window.edit_calculation(inputs) is True
    assert window.input_panel.selected_value() == source


def test_edit_switches_to_the_mode_of_the_calculation(make_window):
    window = make_window({MOD_GRADES: all_branch_modules()[MOD_GRADES]})
    page = window.module_pages[MOD_GRADES]
    assert page.mode == GRADES
    inputs = CalculationInputs(
        MOD_GRADES, "notenauswertung", POINTS, (Decimal(15), Decimal(10))
    )
    assert window.edit_calculation(inputs) is True
    assert page.mode == POINTS
    assert page.mode_buttons[POINTS].isChecked() is True
    panel = window.input_panel
    assert panel.function.parameters[0].name == "Notenpunkte"
    assert panel.le_value.text() == "15, 10"
    panel.btn_done.click()
    assert history(window)[0][0].startswith("Notenauswertung (Punkte)")


def test_entry_of_a_missing_module_works_as_before(make_window, picks):
    window = make_window({MOD_CREDIT: all_branch_modules()[MOD_CREDIT]})
    inputs = '{"module": "mod_percent", "function": "prozent_dazu", "mode": null, ' \
        '"values": ["200", "19"]}'
    window.connection.execute(
        "INSERT INTO CALCULATIONS (calculation, result, branch_id, items, inputs) "
        "VALUES ('% dazu', '238', 4, '[[\"Ergebnis\", \"238\", \"238\"]]', ?);",
        (inputs,),
    )
    window.connection.commit()
    window.refresh_list()
    window._history_clicked(entry_index(window, 0, 0))
    assert picks.edit_titles == []
    assert window.input_text == "238"
    stored = entry_index(window, 0, 0).data(INPUTS_ROLE)
    assert window.editable_function(stored) is None
    assert window.edit_calculation(stored) is False
    assert window.status_bar.currentMessage() == NOT_EDITABLE_MESSAGE


def test_unknown_function_or_mode_is_not_editable(make_window):
    window = make_window({MOD_GRADES: all_branch_modules()[MOD_GRADES]})
    unknown_mode = CalculationInputs(MOD_GRADES, "notenauswertung", "Prozent", ())
    unknown_function = CalculationInputs(MOD_GRADES, "gibt_es_nicht", GRADES, ())
    assert window.editable_function(unknown_mode) is None
    assert window.editable_function(unknown_function) is None


def test_edit_menu_shows_edit_action_first(window, monkeypatch):
    percent_entry(window)
    shown = []

    def fake_exec(menu, _position):
        shown.extend(action.text() for action in menu.actions() if not action.isSeparator())
        return next(a for a in menu.actions() if a.objectName() == "act_edit_calculation")

    monkeypatch.setattr(QMenu, "exec", fake_exec)
    window._history_clicked(entry_index(window, 0, 0))
    assert shown == [
        "Rechnung bearbeiten (% dazu)",
        "Welcher Wert soll übernommen werden?",
        "Vermehrter Grundwert: 238",
        "Prozentwert: 38",
    ]
    assert window.input_panel.le_value.text() == "200"
