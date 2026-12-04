"""Startfenster von JustForYou (Kap. 7.2): setzt Grundrechner, Module und Liste zusammen."""

import re
import sys
import traceback
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from types import TracebackType
from typing import override

from config import PALETTE_DARK, PALETTE_LIGHT
from PyQt6 import QtCore, QtGui, QtWidgets, uic
from PyQt6.QtCore import QSettings, pyqtSlot
from PyQt6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontDatabase,
    QPalette,
)
from sqlcipher3 import dbapi2 as sqlite

from auslieferung.delivery import PasswordHash
from auslieferung.schemes import (
    DARK,
    LIGHT,
    ColorScheme,
    resolve_schemes,
    scheme_or_default,
    text_color_for,
)
from database.result_list import ResultList
from database.storage import settings_path
from db_encryption.history_lock import HistoryLock
from eingabemodul.input_panel import InputPanel
from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    CalculatorError,
    format_number,
    format_plain,
)
from mainwindow import theme
from mainwindow.appearance_dialog import Appearance, AppearanceDialog, clamp_font_size
from mainwindow.background import BackgroundTask
from mainwindow.calculator import CalculatorMixin
from mainwindow.chart import SeriesChart
from mainwindow.extra_widgets import DimOverlay, VerticalLabel
from mainwindow.history_column import HistoryMixin
from mainwindow.module_area import ModuleAreaMixin
from mainwindow.module_page import ModulePage
from mainwindow.shared import (
    BASIC_BRANCH,
    CALC_COLUMN,
    RESULT_PREFIX,
    SPLITTER_STRETCH,
    STATUS_MESSAGE_TIME,
)
from modulregister.registry import all_branch_modules


def make_palette(colors: dict[QPalette.ColorRole, str]) -> QPalette:
    """QPalette aus einer Zuordnung Farbrolle → Farbe (siehe ``config``)."""
    p = QPalette()
    for role, c in colors.items():
        p.setColor(role, QColor(c))
    return p

BASE_DIR = Path(__file__).resolve().parent

UI_FILE = BASE_DIR / "ui" / "mainwindow.ui"

SETTING_THEME = "theme"

SETTING_FONT_FAMILY = "font_family"

SETTING_FONT_SIZE = "font_size"

SETTING_SCHEME = "color_scheme"

SETTING_OLD_BACKGROUND = "background"

SETTING_SPLITTER = "layout/spalten"

SETTING_CALC_COLLAPSED = "layout/rechner_eingeklappt"

COLLAPSED_WIDTH = 68

SWITCH_SIZE = QtCore.QSize(52, 28)

SIDE_MARGIN = 18

SIDE_MAX_WIDTH = 520

FRACTION_NUMERATOR = re.compile(r"(?<![0-9,./])[0-9]+$")

KEY_ROLES = ("digit", "op", "func")


class Mainwindow(CalculatorMixin, HistoryMixin, ModuleAreaMixin):
    """
    Startfenster: Modulbereich, Grundrechner und Ergebnisliste (Kap. 7.2).

    Branchenmodule kommen ausschließlich über ``modules`` (Modul-Key →
    ``BranchModule``, Reihenfolge = Reihenfolge der Seiten). Ohne Angabe
    werden alle vorhandenen Module gezeigt. Jedes Modul bringt seinen Namen für
    die Ergebnisliste selbst mit (``branch_name``); das Hauptfenster kennt
    keine einzelnen Module. ``schemes`` sind die freigegebenen Farbschemata
    (Schlüssel der Vorlagen oder eigene Schemata, bei der Auslieferung höchstens
    vier); ohne Angabe stehen alle Vorlagen zur Wahl. ``password`` ist der
    Passwort-Hash aus der Lieferung; dann legt der Endkunde kein eigenes
    Passwort fest (siehe ``HistoryLock``).
    """


    def __init__(
        self,
        connection: sqlite.Connection | None,
        modules: dict[str, BranchModule] | None = None,
        schemes: Sequence[str | ColorScheme] | None = None,
        password: PasswordHash | None = None,
    ) -> None:
        """Hauptfenster aus der .ui-Datei laden; Module, Ergebnisliste, Darstellung einrichten."""
        super().__init__()
        self.preset_password = password
        uic.loadUi(str(UI_FILE), self)
        self.keypad_keys = [
            button
            for button in self.page_keypad.findChildren(QtWidgets.QPushButton)
            if button.property("role") in KEY_ROLES
        ]
        self.key_size: int | None = None
        self.results = ResultList(connection)
        self.closed = False
        loaded = all_branch_modules() if modules is None else modules
        self.modules = dict(loaded)
        self.schemes: tuple[ColorScheme, ...] = resolve_schemes(schemes)
        self.charts: dict[str, SeriesChart] = {}
        self.showMaximized()

        self.last_result: Decimal | None = None
        self.input_text = ""
        self.background_tasks: set[BackgroundTask] = set()
        sys.excepthook = self._report_unexpected_error
        self.just_calculated = False
        self.showing_fraction = False

        self.status_bar = self.statusBar()
        self.status_calc_count = QtWidgets.QLabel()
        self.status_bar.addPermanentWidget(self.status_calc_count)
        self.settings = QSettings(str(settings_path()), QtCore.QSettings.Format.IniFormat)
        self.calculator_collapsed = False
        self._setup_columns()
        self._setup_splitter()
        self._setup_calc_pages()
        self._setup_history()
        self.refresh_list()
        self.theme_name = self._stored_theme()
        self.appearance = self._stored_appearance()
        self._setup_modules()
        self._build_file_menu()
        self.act_clear_history.setEnabled(self.connection is not None)
        self._build_view_menu()
        self._setup_display()
        QtWidgets.QApplication.instance().setStyle(QtWidgets.QStyleFactory.create("Fusion"))
        theme.load_fonts()
        self._refresh_style()
        self._setup_keyboard()
        self.dim_overlay = DimOverlay(self)
        self.input_panel.side_frame = self._side_window
        self.set_calculator_collapsed(
            str(self.settings.value(SETTING_CALC_COLLAPSED, False)).lower() == "true", save=False
        )
        self.te_calc_display.installEventFilter(self)
        self.centralWidget().installEventFilter(self)
        self.frm_calc_body.installEventFilter(self)

    def _setup_columns(self) -> None:
        """
        Spalten von links: Grundrechner (einklappbar), Module, Ergebnisliste.

        Eingeklappt bleibt vom Grundrechner nur ein schmaler Streifen mit
        „Ausklappen“. Vor der Ergebnisliste liegt ein Schloss (``HistoryLock``),
        solange keine Verbindung zur Datenbank besteht.
        """
        splitter = self.spl_main
        self.frm_calc_collapsed = self._build_collapsed_calculator()
        splitter.insertWidget(0, self.frm_calc_collapsed)
        splitter.insertWidget(CALC_COLUMN, self.frm_calc_body)
        self.btn_calc_collapse = self._switch_button(
            "btn_calc_collapse", "◀", "Grundrechner einklappen"
        )
        self.btn_calc_collapse.clicked.connect(lambda: self.set_calculator_collapsed(True))
        self.lay_calc_header.insertWidget(0, self.btn_calc_collapse)

        self.wdg_history = QtWidgets.QWidget()
        self.wdg_history.setObjectName("wdg_history")
        splitter.replaceWidget(splitter.indexOf(self.tv_calc_history), self.wdg_history)
        column = QtWidgets.QVBoxLayout(self.wdg_history)
        column.setContentsMargins(0, 0, 0, 0)
        self.history_lock = HistoryLock(password=self.preset_password)
        self.history_lock.unlocked.connect(self.unlock_history)
        column.addWidget(self.history_lock)
        column.addWidget(self.tv_calc_history)
        self._show_history_lock(self.connection is None)

    @staticmethod
    def _switch_button(name: str, text: str, tooltip: str) -> QtWidgets.QPushButton:
        """Kleine runde Umschalttaste mit Tooltip bauen."""
        button = QtWidgets.QPushButton(text)
        button.setObjectName(name)
        button.setProperty("role", "switch")
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setFixedSize(SWITCH_SIZE)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.setAutoDefault(False)
        return button

    def _build_collapsed_calculator(self) -> QtWidgets.QFrame:
        """Schmale Leiste für den eingeklappten Grundrechner bauen."""
        frame = QtWidgets.QFrame()
        frame.setObjectName("frm_calc_collapsed")
        frame.setFixedWidth(COLLAPSED_WIDTH)
        layout = QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(8, 18, 8, 18)
        layout.setSpacing(16)
        self.btn_calc_expand = self._switch_button(
            "btn_calc_expand", "▶", "Grundrechner ausklappen"
        )
        self.btn_calc_expand.clicked.connect(lambda: self.set_calculator_collapsed(False))
        layout.addWidget(self.btn_calc_expand, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        self.lbl_calc_collapsed = VerticalLabel("GRUNDRECHNER")
        self.lbl_calc_collapsed.setObjectName("lbl_calc_collapsed")
        self.lbl_calc_collapsed.setProperty("role", "section")
        layout.addWidget(self.lbl_calc_collapsed, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        frame.hide()
        return frame

    def set_calculator_collapsed(self, collapsed: bool, save: bool = True) -> bool:
        """
        Grundrechner ein- oder ausklappen; True, wenn der Zustand jetzt so ist.

        Während einer Parametereingabe bleibt er offen, weil das Eingabefeld darin
        liegt. Eingeklappt reagieren die Tasten des Grundrechners nicht.
        """
        if collapsed and self.input_panel.is_active():
            self.status_bar.showMessage(
                "Während einer Eingabe lässt sich der Grundrechner nicht einklappen.",
                STATUS_MESSAGE_TIME,
            )
            return False
        self.calculator_collapsed = collapsed
        self.frm_calc_body.setVisible(not collapsed)
        self.frm_calc_collapsed.setVisible(collapsed)
        self._set_shortcuts_enabled(not collapsed and not self.input_panel.is_active())
        if save:
            self.settings.setValue(SETTING_CALC_COLLAPSED, collapsed)
        if not collapsed:
            self.fit_timer.start()
        return True

    @contextmanager
    def _side_window(self, dialog: QtWidgets.QDialog) -> Iterator[None]:
        """
        Nebenrechnung als festes Fenster im freien Teil der Modulspalte.

        Sie beginnt unter der letzten Funktionsschaltfläche (``ModulePage.free_top``),
        beim Finanzrechner auf dem Kursdiagramm. Reicht der Platz darunter nicht,
        rückt sie so weit nach oben, dass sie unten mit der Spalte abschließt.

        Solange sie offen ist, liegt ein grauer Filter über dem Hauptfenster,
        damit klar ist, dass gerade das neue Fenster bedient wird.
        """
        area = self.stk_modules
        dialog.ensurePolished()
        dialog.adjustSize()
        hint = dialog.sizeHint()
        width = max(hint.width(), min(area.width() - 2 * SIDE_MARGIN, SIDE_MAX_WIDTH))
        page = area.currentWidget()
        top = SIDE_MARGIN
        if isinstance(page, ModulePage):
            top = page.mapTo(area, QtCore.QPoint(0, page.free_top())).y()
        top = max(SIDE_MARGIN, min(top, area.height() - SIDE_MARGIN - hint.height()))
        corner = area.mapToGlobal(QtCore.QPoint((area.width() - width) // 2, top))
        dialog.setGeometry(QtCore.QRect(corner, QtCore.QSize(width, hint.height())))
        self.dim_overlay.cover()
        try:
            yield
        finally:
            self.dim_overlay.hide()

    def _setup_splitter(self) -> None:
        """
        Rechner | Module | Ergebnisliste: Breiten per Maus änderbar und gespeichert.

        Ohne gespeicherte Breiten gilt das Verhältnis ``SPLITTER_STRETCH``. Die
        gesetzten Größen bestimmen auch, wie der Splitter beim Vergrößern des
        Fensters verteilt; ohne sie richtet er sich nach den Size-Hints.
        """
        for index, stretch in enumerate(SPLITTER_STRETCH):
            self.spl_main.setStretchFactor(index, stretch)
        state = self.settings.value(SETTING_SPLITTER)
        if not isinstance(state, QtCore.QByteArray) or not self.spl_main.restoreState(state):
            self.spl_main.setSizes([1000 * stretch for stretch in SPLITTER_STRETCH])
        self.spl_main.splitterMoved.connect(self._save_splitter)

    def _save_splitter(self) -> None:
        """Aufteilung der Spalten in den Einstellungen speichern."""
        self.settings.setValue(SETTING_SPLITTER, self.spl_main.saveState())

    def _setup_calc_pages(self) -> None:
        """
        Seiten des Rechnergehäuses unter der Anzeige (Kap. 7.2).

        Gezeigt wird die Tastatur, das Eingabemodul oder die Tabelle eines
        Ergebnisses mit mehreren Werten.

        Die Seiten zählen nicht für die Größe des Stapels; wie viel Höhe die
        Anzeige abgibt, regelt allein ``_fit_calculator`` über ihre Maximalhöhe.
        """
        self.pending_function: tuple[str, BranchFunction] | None = None
        self.input_panel = InputPanel()
        self.input_panel.finished.connect(self._input_finished)
        self.input_panel.cancelled.connect(self._input_cancelled)
        self.stk_calc.addWidget(self.input_panel)
        self.stk_calc.addWidget(self._build_result_page())
        ignored = QtWidgets.QSizePolicy.Policy.Ignored
        for index in range(self.stk_calc.count()):
            self.stk_calc.widget(index).setSizePolicy(ignored, ignored)
        self._select_calc_page(self.page_keypad)
        self.input_panel.installEventFilter(self)
        self.input_panel.wdg_input.installEventFilter(self)
        for button in self.keypad_keys:
            button.clicked.connect(self.show_keypad)

    @override
    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:
        """Resize/LayoutRequest startet fit_timer; Tasten im Display gehen ans Panel oder Feld."""
        if event.type() == QtCore.QEvent.Type.Resize and obj in (
            self.centralWidget(),
            self.te_calc_display,
            self.frm_calc_body,
        ):
            self.fit_timer.start()
        if (
            event.type() == QtCore.QEvent.Type.LayoutRequest
            and obj in (self.input_panel, self.input_panel.wdg_input)
            and self.stk_calc.currentWidget() is self.input_panel
        ):
            self.fit_timer.start()
        if (
            obj is self.te_calc_display
            and event.type() == QtCore.QEvent.Type.KeyPress
            and self.input_panel.is_active()
        ):
            return self.input_panel.handle_key(event)
        if (
            obj is self.te_calc_display
            and event.type() == QtCore.QEvent.Type.KeyPress
            and self.just_calculated
        ):
            text = event.text()
            if text and text.isprintable():
                self.just_calculated = False
                if text in "+-*/×" and self.last_result is not None:
                    self._set_input("Ans" + text)
                else:
                    self._set_input(text)
                return True
        return super().eventFilter(obj, event)

    @pyqtSlot()
    def on_btn_calc_0_clicked(self) -> None:
        """Ziffer 0 eingeben."""
        self._insert("0")

    @pyqtSlot()
    def on_btn_calc_1_clicked(self) -> None:
        """Ziffer 1 eingeben."""
        self._insert("1")

    @pyqtSlot()
    def on_btn_calc_2_clicked(self) -> None:
        """Ziffer 2 eingeben."""
        self._insert("2")

    @pyqtSlot()
    def on_btn_calc_3_clicked(self) -> None:
        """Ziffer 3 eingeben."""
        self._insert("3")

    @pyqtSlot()
    def on_btn_calc_4_clicked(self) -> None:
        """Ziffer 4 eingeben."""
        self._insert("4")

    @pyqtSlot()
    def on_btn_calc_5_clicked(self) -> None:
        """Ziffer 5 eingeben."""
        self._insert("5")

    @pyqtSlot()
    def on_btn_calc_6_clicked(self) -> None:
        """Ziffer 6 eingeben."""
        self._insert("6")

    @pyqtSlot()
    def on_btn_calc_7_clicked(self) -> None:
        """Ziffer 7 eingeben."""
        self._insert("7")

    @pyqtSlot()
    def on_btn_calc_8_clicked(self) -> None:
        """Ziffer 8 eingeben."""
        self._insert("8")

    @pyqtSlot()
    def on_btn_calc_9_clicked(self) -> None:
        """Ziffer 9 eingeben."""
        self._insert("9")

    @pyqtSlot()
    def on_btn_calc_comma_clicked(self) -> None:
        """Dezimalkomma eingeben."""
        self._insert(",")

    @pyqtSlot()
    def on_btn_calc_add_clicked(self) -> None:
        """Pluszeichen eingeben, nach einem Ergebnis mit Ans davor."""
        self._insert("+", True)

    @pyqtSlot()
    def on_btn_calc_subtract_clicked(self) -> None:
        """Minuszeichen eingeben, nach einem Ergebnis mit Ans davor."""
        self._insert("−", True)

    @pyqtSlot()
    def on_btn_calc_multiply_clicked(self) -> None:
        """Malzeichen eingeben, nach einem Ergebnis mit Ans davor."""
        self._insert("×", True)

    @pyqtSlot()
    def on_btn_calc_divide_clicked(self) -> None:
        """Geteiltzeichen eingeben, nach einem Ergebnis mit Ans davor."""
        self._insert("÷", True)

    @pyqtSlot()
    def on_btn_calc_paren_open_clicked(self) -> None:
        """Öffnende Klammer eingeben."""
        self._insert("(")

    @pyqtSlot()
    def on_btn_calc_paren_close_clicked(self) -> None:
        """Schließende Klammer eingeben."""
        self._insert(")")

    @pyqtSlot()
    def on_btn_calc_ans_clicked(self) -> None:
        """Platzhalter Ans für das letzte Ergebnis eingeben."""
        self._insert("Ans")

    @pyqtSlot()
    def on_btn_calc_negate_clicked(self) -> None:
        """Vorzeichen der letzten Zahl umschalten, nach einem Ergebnis −Ans beginnen."""
        self.showing_fraction = False
        if self.just_calculated:
            self.just_calculated = False
            self._set_input("−Ans" if self.last_result is not None else "−")
            return
        self._set_input(self._toggled_sign(self.input_text))

    @pyqtSlot()
    def on_btn_calc_fraction_clicked(self) -> None:
        """Bruchstrich nach einem ganzzahligen Zähler: 3, a/b, 4 ergibt 3/4 (/F170/)."""
        if self.just_calculated or FRACTION_NUMERATOR.search(self.input_text) is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Für einen Bruch zuerst den Zähler als ganze Zahl eingeben."
            )
            return
        self.showing_fraction = False
        self._set_input(self.input_text + "/")

    @pyqtSlot()
    def on_btn_calc_frac_toggle_clicked(self) -> None:
        """Letzte Zahl bzw. das Ergebnis zwischen Bruch und Dezimalzahl umschalten."""
        if self.just_calculated or self.showing_fraction:
            self._toggle_result_fraction()
            return

        converted = self._toggled_fraction(self.input_text)
        if converted is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Es gibt noch keine Zahl zum Umwandeln."
            )
            return
        self._set_input(converted)

    @pyqtSlot()
    def on_btn_calc_clear_clicked(self) -> None:
        """Eingabe vollständig löschen."""
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input("")

    @pyqtSlot()
    def on_btn_calc_backspace_clicked(self) -> None:
        """Letztes Zeichen der Eingabe löschen."""
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input(self.input_text[:-1])

    @pyqtSlot()
    def on_btn_calc_equals_clicked(self) -> None:
        """Letzte Zeile, Ans durch (Wert) ersetzen, ausrechnen, anzeigen, speichern."""
        if self.just_calculated:
            return

        text = self.input_text.strip()
        if not text:
            return

        expression = text.splitlines()[-1].strip()

        if "Ans" in expression:
            if self.last_result is None:
                QtWidgets.QMessageBox.warning(
                    self, "Hinweis", "Es gibt noch kein vorheriges Ergebnis (Ans)."
                )
                return
            expression_calc = expression.replace("Ans", f"({format_plain(self.last_result)})")
            answer = format_number(self.last_result)
            answer = f"({answer})" if self.last_result < 0 else answer
            expression = expression.replace("Ans", answer)
        else:
            expression_calc = expression

        expression_calc = expression_calc.replace("(-)", "-")

        try:
            result = self._calculate_expression(expression_calc)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        result_text = format_number(result)
        self._set_input(f"{self.input_text}\n{RESULT_PREFIX}{result_text}")
        self.last_result = result
        self.just_calculated = True
        self.showing_fraction = False

        self._save_calculation(expression, result_text, BASIC_BRANCH)

    def _report_unexpected_error(
        self, kind: type[BaseException], error: BaseException, trace: TracebackType | None
    ) -> None:
        """Unerwarteten Fehler ausgeben und in der Statuszeile melden."""
        traceback.print_exception(kind, error, trace)
        self.status_bar.showMessage(f"Unerwarteter Fehler: {kind.__name__}: {error}")

    def _build_view_menu(self) -> None:
        """Ansicht: Hell/Dunkel und der Darstellungsdialog (/F60/)."""
        for switch in (self.btn_view_theme, self.act_view_light):
            switch.toggled.connect(
                lambda on: self.apply_theme(LIGHT if on else DARK)
            )
        self.menu_view.addSeparator()
        self.act_appearance = QAction("Darstellung …", self)
        self.act_appearance.setStatusTip("Schriftart, Schriftgröße und Farbschema wählen")
        self.act_appearance.triggered.connect(self.open_appearance)
        self.menu_view.addAction(self.act_appearance)

    def _stored_theme(self) -> str:
        """Gespeichertes Farbthema, hell oder dunkel."""
        return LIGHT if self.settings.value(SETTING_THEME) == LIGHT else DARK

    def _stored_appearance(self) -> Appearance:
        """Gespeicherte Darstellung (/W30/), sonst Systemschrift, 10 pt und erstes Schema."""
        family = self.settings.value(SETTING_FONT_FAMILY)
        try:
            size = int(self.settings.value(SETTING_FONT_SIZE, theme.BASE_FONT_SIZE))
        except (TypeError, ValueError):
            size = theme.BASE_FONT_SIZE
        stored = Appearance(
            family if isinstance(family, str) else "",
            size,
            str(self.settings.value(SETTING_SCHEME, "")),
        )
        return self._checked_appearance(stored)

    def _checked_appearance(self, appearance: Appearance) -> Appearance:
        """Darstellung mit gültiger Größe und einem freigegebenen Farbschema."""
        family = appearance.family.strip() or QtWidgets.QApplication.font().family()
        scheme = scheme_or_default(appearance.scheme, self.schemes).key
        return Appearance(family, clamp_font_size(appearance.size), scheme)

    @property
    def scheme(self) -> ColorScheme:
        """Das aktuelle Farbschema (immer eines der freigegebenen)."""
        return scheme_or_default(self.appearance.scheme, self.schemes)

    def default_appearance(self) -> Appearance:
        """Standarddarstellung für „Zurücksetzen“: Systemschrift, 10 pt, erstes Schema."""
        family = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
        scheme = self.schemes[0].key
        return Appearance(family, theme.BASE_FONT_SIZE, scheme)

    def open_appearance(self) -> None:
        """
        Darstellungsdialog: Änderungen zeigt nur seine Vorschau.

        Erst „Übernehmen“ wendet sie auf alle offenen Fenster an (/T90/) und
        speichert sie; „Abbrechen“ lässt das Programm unverändert.
        """
        dialog = AppearanceDialog(
            self.appearance,
            self.default_appearance(),
            self,
            schemes=self.schemes,
            theme=self.theme_name,
        )
        try:
            if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
                self.apply_appearance(dialog.appearance())
        finally:
            dialog.deleteLater()

    def apply_appearance(self, appearance: Appearance) -> None:
        """Darstellung anwenden und für den nächsten Start speichern (/M100/, /W30/)."""
        self.appearance = self._checked_appearance(appearance)
        self._save_appearance()
        self._refresh_style()

    def _save_appearance(self) -> None:
        """Schrift, Schriftgröße und Farbschema in den Einstellungen speichern."""
        self.settings.setValue(SETTING_FONT_FAMILY, self.appearance.family)
        self.settings.setValue(SETTING_FONT_SIZE, self.appearance.size)
        self.settings.setValue(SETTING_SCHEME, self.appearance.scheme)
        self.settings.remove(SETTING_OLD_BACKGROUND)

    def apply_theme(self, name: str) -> None:
        """Hell/Dunkel umschalten: das Farbschema bleibt, es zeigt seine andere Hälfte."""
        self.theme_name = LIGHT if name == LIGHT else DARK
        self.settings.setValue(SETTING_THEME, self.theme_name)
        self._refresh_style()

    def _refresh_style(self) -> None:
        """Palette, Schrift und Stylesheet nach Thema und Darstellung neu setzen."""
        is_light = self.theme_name == LIGHT
        app = QtWidgets.QApplication.instance()
        palette = make_palette(PALETTE_LIGHT if is_light else PALETTE_DARK)
        background = self.scheme.background(self.theme_name)
        palette.setColor(QPalette.ColorRole.Window, QColor(background))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(text_color_for(background)))
        app.setPalette(palette)
        font = QFont(self.appearance.family)
        font.setPointSize(self.appearance.size)
        app.setFont(font)
        self.setProperty("theme", self.theme_name)
        self.setStyleSheet(theme.stylesheet(self.appearance, self.scheme, self.theme_name))
        for switch in (self.btn_view_theme, self.act_view_light):
            switch.blockSignals(True)
            switch.setChecked(is_light)
            switch.blockSignals(False)
        self.key_size = None
        self._fit_calculator()

    @override
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Tasten ohne Ziel landen während einer Parametereingabe im Eingabemodul."""
        if self.input_panel.is_active() and self.input_panel.handle_key(event):
            return
        super().keyPressEvent(event)

    @override
    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """Beim Schließen Spaltenaufteilung speichern und Datenbank schließen."""
        self.closed = True
        self._save_splitter()
        self._close_db()
        event.accept()
