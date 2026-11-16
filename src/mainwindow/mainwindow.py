import re
import sys
import traceback
from datetime import date, datetime
from html import escape
from pathlib import Path
from typing import override

from config import CHECK_IF_UNSAVED, PALETTE_DARK, PALETTE_LIGHT
from PyQt6 import QtCore, QtWidgets, uic
from PyQt6.QtCore import QSettings, pyqtSlot
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPalette,
    QPen,
    QPolygon,
    QPolygonF,
    QStandardItem,
    QStandardItemModel,
    QTextCharFormat,
    QTextDocument,
    QTextImageFormat,
)

from branchenmodule.mod_credit import CreditCalculator
from branchenmodule.mod_finance import CURRENCIES, STOCKS, FinanceCalculator
from branchenmodule.mod_grades import MAX_POINTS, MIN_POINTS, GradeCalculator
from branchenmodule.mod_it import ITCalculator
from branchenmodule.mod_mathfunctions import MathFunctions
from branchenmodule.mod_percent import (
    GROSS_FROM_NET,
    NET_FROM_GROSS,
    PERCENT_ADD,
    PERCENT_OF,
    PERCENT_OPERATORS,
    PERCENT_RATE,
    PERCENT_SUBTRACT,
    PercentCalculator,
)
from db_encryption.change_password import ChangePassword
from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import (
    CalculatorError,
    format_cents,
    format_euro,
    format_number,
    round_significant,
)


def make_palette(colors):
    p = QPalette()
    for role, c in colors.items():
        p.setColor(role, QColor(c))
    return p


BASE_DIR = Path(__file__).resolve().parent
UI_FILE = BASE_DIR / "ui" / "mainwindow.ui"

BRANCH_BASIC = 1
BRANCH_FINANCE = 2
BRANCH_GRADES = 3
BRANCH_PERCENT = 4
BRANCH_CREDIT = 5
BRANCH_IT = 6
BRANCHES = (
    (BRANCH_BASIC, "Grundrechner"),
    (BRANCH_FINANCE, "Finanzrechner"),
    (BRANCH_GRADES, "Notenrechner"),
    (BRANCH_PERCENT, "Prozentrechner"),
    (BRANCH_CREDIT, "Kreditrechner"),
    (BRANCH_IT, "IT-Rechner"),
)
BRANCH_NAMES = dict(BRANCHES)
MAX_INPUT_DISPLAY = 2000
RESULT_ROLE = QtCore.Qt.ItemDataRole.UserRole
TIME_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
BRANCH_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2
COUNT_ROLE = QtCore.Qt.ItemDataRole.UserRole + 3
DAY_ROLE = QtCore.Qt.ItemDataRole.UserRole + 4
ALIGN_LEFT = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
ALIGN_RIGHT = QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
WEEKDAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
ROW_PADDING = 8
LINE_GAP = 3
TAG_PADDING = 6
RESULT_FONT_SCALE = 1.15
TAG_FONT_SCALE = 0.85
MUTED_SHARE = 0.6
TOOLTIP_FROM_LENGTH = 50
MAX_DISPLAY_LENGTH = 300
FRACTION_TEXT = re.compile(r"(-?)(?:([0-9]+) )?([0-9]+)/([0-9]+)")
FRACTION_IN_INPUT = re.compile(r"(?<![0-9,.])([0-9]+)/([0-9]*)")
NR_PREFIX = "NR: "
REUSABLE_BRANCHES = ("Grundrechner", "Prozentrechner")
CREDIT_BRANCH = "Kreditrechner"
CREDIT_TASK_PREFIX = "Ratenkredit: "
SINGLE_REPAYMENT_PREFIX = "Einmalige Rückzahlung: "
CREDIT_VALUE = re.compile(r"(?:(Zinsen|Laufzeit|Rate|Zielrate) )?([0-9]+(?:,[0-9]+)?) ")
STATUS_MESSAGE_TIME = 4000
CHART_LINE_LIGHT = QColor("#2A78D6")
CHART_LINE_DARK = QColor("#3987E5")
CHART_PADDING = 12
CHART_TICK_COUNT = 4
MONTHS = ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
BADGE_SIZE = 38
NUMPAD_KEY_SCALE = 1.5
NUMPAD_CAPTION_SCALE = 0.85
SIGN_CONTEXT = "(+−-×*÷/^√ "
TRAILING_NUMBER = re.compile(r"(?:[0-9]+/[0-9]+|[0-9]+(?:,[0-9]*)?|Ans)$")
NUMPAD_KEYS = (
    ("np_clear", "C", "Löschen"),
    ("np_inherit", "⇥", "Übernehmen"),
    ("np_ans", "↺", "Ans"),
    ("np_back", "⌫", "Zurück"),
    ("np_dec_frac", "½", "Dezimal/Bruch"),
    ("np_minus_bracket", "±", "Vorzeichen"),
)
TAB_TILES = (
    ("btn_potence", "xⁿ", "Potenz", "2 ^ 10 = 1024"),
    ("btn_sqroot", "√", "Quadratwurzel", "√ 81 = 9"),
    ("btn_faculty", "n!", "Fakultät", "5 ! = 120"),
    ("btn_prc_dazu", "+%", "Prozent dazu", "200 %dazu 19 = 238"),
    ("btn_prc_weg", "−%", "Prozent weg", "200 %weg 15 = 170"),
    ("btn_prc_davon", "%", "Prozent davon", "250 %davon 12 = 30"),
    ("btn_prc_satz", "?%", "Prozentsatz", "80 %Satz 20 = 25 %"),
    ("btn_br_net", "B", "Brutto aus Netto", "100 € bei 19 % = 119,00 €"),
    ("btn_net_br", "N", "Netto aus Brutto", "119 € bei 19 % = 100,00 €"),
    ("btn_credits", "€", "Kreditberechnung", "Ergebnis erscheint im Formular und in der Historie"),
    ("btn_conversion_change", "⇄", "Tauschen", "Quelle ↔ Ziel"),
    ("btn_currency_conversion", "€$", "Umrechnen", "zum Tageskurs"),
    ("btn_stocks", "↗", "Aktienkurs abrufen", "Kurs und Verlauf laden"),
    ("btn_it_image", "▣", "Bild", "Einzelbild ohne Zeit"),
    ("btn_it_video", "▶", "Video", "Mit Bildrate und Zeit"),
    ("btn_credit_2", "MB", "Bildgröße berechnen", "Ergebnis in binären und dezimalen Einheiten"),
    ("btn_grades", "Ø", "Notenberechnung", "Durchschnitt und Zeugnisempfehlung"),
)
REQUIRED_COLOR = QColor("#E08A00")
TARGET_COLOR = QColor("#2F7DE1")


def blend(first, second, share):
    return QColor(
        round(first.red() * share + second.red() * (1 - share)),
        round(first.green() * share + second.green() * (1 - share)),
        round(first.blue() * share + second.blue() * (1 - share)),
    )


def stacked_fraction_width(metrics, numerator, denominator):
    widest = max(metrics.horizontalAdvance(numerator), metrics.horizontalAdvance(denominator))
    return widest + 6


def draw_stacked_fraction(painter, metrics, left, middle, numerator, denominator):
    width = stacked_fraction_width(metrics, numerator, denominator)
    height = metrics.height()
    painter.drawText(
        QtCore.QRect(left, middle - height - 1, width, height),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        numerator,
    )
    painter.drawLine(left, middle, left + width, middle)
    painter.drawText(
        QtCore.QRect(left, middle + 2, width, height),
        QtCore.Qt.AlignmentFlag.AlignCenter,
        denominator,
    )
    return width


class HistoryDelegate(QtWidgets.QStyledItemDelegate):
    @staticmethod
    def _result_font(font):
        result_font = QFont(font)
        result_font.setBold(True)
        result_font.setPointSizeF(font.pointSizeF() * RESULT_FONT_SCALE)
        return result_font

    @override
    def sizeHint(self, option, index):
        line_height = option.fontMetrics.height()
        if not index.parent().isValid():
            return QtCore.QSize(0, line_height + 2 * ROW_PADDING)

        line_height = self._top_height(option.fontMetrics, index.data())

        result_height = QFontMetrics(self._result_font(option.font)).height()
        if FRACTION_TEXT.fullmatch(index.data(RESULT_ROLE)):
            result_height = 2 * result_height + 4
        return QtCore.QSize(0, line_height + LINE_GAP + result_height + 2 * ROW_PADDING)

    def paint(self, painter, option, index):
        painter.save()
        text_color = option.palette.color(QPalette.ColorRole.Text)
        base_color = option.palette.color(QPalette.ColorRole.Base)
        if index.parent().isValid():
            self._paint_entry(painter, option, index, text_color, base_color)
        else:
            self._paint_day(painter, option, index, text_color, base_color)
        painter.restore()

    @staticmethod
    def _paint_day(painter, option, index, text_color, base_color):
        rect = option.rect
        muted = blend(text_color, base_color, MUTED_SHARE)
        painter.fillRect(rect, blend(text_color, base_color, 0.07))

        arrow_x = rect.left() + ROW_PADDING + 5
        arrow_y = rect.center().y()
        if option.widget.isExpanded(index):
            arrow = ((-5, -2), (5, -2), (0, 4))
        else:
            arrow = ((-2, -5), (-2, 5), (4, 0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(muted)
        painter.drawPolygon(QPolygon([QtCore.QPoint(arrow_x + x, arrow_y + y) for x, y in arrow]))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        area = rect.adjusted(ROW_PADDING + 18, 0, -ROW_PADDING, 0)
        day_font = QFont(option.font)
        day_font.setBold(True)
        painter.setFont(day_font)
        painter.setPen(text_color)
        painter.drawText(area, ALIGN_LEFT, index.data())

        count = index.data(COUNT_ROLE)
        painter.setFont(option.font)
        painter.setPen(muted)
        painter.drawText(area, ALIGN_RIGHT, f"{count} Rechnung{'' if count == 1 else 'en'}")

    def _paint_entry(self, painter, option, index, text_color, base_color):
        rect = option.rect.adjusted(ROW_PADDING + 4, ROW_PADDING, -ROW_PADDING, -ROW_PADDING)
        metrics = QFontMetrics(option.font)

        painter.setPen(blend(text_color, base_color, 0.12))
        painter.drawLine(rect.left(), option.rect.bottom(), rect.right(), option.rect.bottom())

        painter.setFont(option.font)
        painter.setPen(blend(text_color, base_color, MUTED_SHARE))
        calculation = index.data()
        top_height = self._top_height(metrics, calculation)
        top = QtCore.QRect(rect.left(), rect.top(), rect.width(), top_height)
        time_text = index.data(TIME_ROLE)
        painter.drawText(top, ALIGN_RIGHT, time_text)
        available = rect.width() - metrics.horizontalAdvance(time_text) - 16
        if FRACTION_IN_INPUT.search(calculation):
            self._draw_expression(painter, metrics, top, available, calculation)
        else:
            elided = metrics.elidedText(
                calculation, QtCore.Qt.TextElideMode.ElideRight, available
            )
            painter.drawText(top, ALIGN_LEFT, elided)

        bottom = QtCore.QRect(rect)
        bottom.setTop(top.bottom() + LINE_GAP + 1)
        tag_width = self._paint_tag(
            painter, bottom, index.data(BRANCH_ROLE), option.font, text_color, base_color
        )
        self._paint_result(
            painter,
            bottom.adjusted(tag_width + 12, 0, 0, 0),
            index.data(RESULT_ROLE),
            option.font,
            text_color,
        )

    @staticmethod
    def _paint_tag(painter, rect, text, font, text_color, base_color):
        tag_font = QFont(font)
        tag_font.setPointSizeF(font.pointSizeF() * TAG_FONT_SCALE)
        metrics = QFontMetrics(tag_font)
        width = metrics.horizontalAdvance(text) + 2 * TAG_PADDING
        height = metrics.height() + 2
        tag = QtCore.QRect(rect.left(), rect.center().y() - height // 2, width, height)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(blend(text_color, base_color, 0.09))
        painter.drawRoundedRect(tag, 4, 4)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        painter.setFont(tag_font)
        painter.setPen(blend(text_color, base_color, 0.7))
        painter.drawText(tag, QtCore.Qt.AlignmentFlag.AlignCenter, text)
        return width

    def _paint_result(self, painter, rect, result, font, color):
        painter.setFont(self._result_font(font))
        painter.setPen(color)
        match = FRACTION_TEXT.fullmatch(result)
        if match:
            self._draw_fraction(painter, rect, match.groups())
            return

        text = painter.fontMetrics().elidedText(
            result, QtCore.Qt.TextElideMode.ElideRight, rect.width()
        )
        painter.drawText(rect, ALIGN_RIGHT, text)

    @staticmethod
    def _draw_fraction(painter, rect, parts):
        sign, whole, numerator, denominator = parts
        metrics = painter.fontMetrics()
        prefix = f"{sign}{whole or ''}"
        prefix_width = metrics.horizontalAdvance(prefix) + 3 if prefix else 0
        width = stacked_fraction_width(metrics, numerator, denominator)
        left = rect.right() - width - prefix_width
        if prefix:
            painter.drawText(
                QtCore.QRect(left, rect.top(), prefix_width, rect.height()),
                QtCore.Qt.AlignmentFlag.AlignVCenter,
                prefix,
            )
            left += prefix_width

        draw_stacked_fraction(painter, metrics, left, rect.center().y(), numerator, denominator)

    @staticmethod
    def _top_height(metrics, calculation):
        if FRACTION_IN_INPUT.search(calculation):
            return 2 * metrics.height() + 3
        return metrics.height()

    @staticmethod
    def _draw_expression(painter, metrics, area, available, text):
        painter.setClipRect(QtCore.QRect(area.left(), area.top(), available, area.height()))
        left = area.left()
        parts = FRACTION_IN_INPUT.split(text)
        for index in range(0, len(parts), 3):
            width = metrics.horizontalAdvance(parts[index])
            segment = QtCore.QRect(left, area.top(), width, area.height())
            painter.drawText(segment, ALIGN_LEFT, parts[index])
            left += width
            if index + 2 < len(parts):
                left += draw_stacked_fraction(
                    painter, metrics, left, area.center().y(), parts[index + 1], parts[index + 2]
                )
        painter.setClipping(False)


class BackgroundSignals(QtCore.QObject):
    finished = QtCore.pyqtSignal(object, object)
    failed = QtCore.pyqtSignal(object, str)


class BackgroundTask(QtCore.QRunnable):
    def __init__(self, work, on_finished, button):
        super().__init__()
        self.work = work
        self.on_finished = on_finished
        self.button = button
        self.signals = BackgroundSignals()
        self.setAutoDelete(False)

    def run(self):
        try:
            result = self.work()
        except Exception as error:
            self.signals.failed.emit(self, str(error))
        else:
            self.signals.finished.emit(self, result)


class StockChart(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.symbol = ""
        self.history = []
        self.hover_index = None
        self.setMouseTracking(True)

    def set_history(self, symbol, history):
        self.symbol = symbol
        self.history = history
        self.hover_index = None
        prices = [price for _day, price in history]
        self.setAccessibleDescription(
            f"{symbol}: zuletzt {format_euro(prices[-1])}, "
            f"Minimum {format_euro(min(prices))}, Maximum {format_euro(max(prices))}"
        )
        self.update()

    def ticks(self):
        prices = [price for _day, price in self.history]
        low, high = min(prices), max(prices)
        rough = (high - low or abs(high) or 1) / CHART_TICK_COUNT
        scale = 1.0
        while scale * 10 <= rough:
            scale *= 10
        while scale > rough:
            scale /= 10
        step = next(scale * factor for factor in (1, 2, 2.5, 5, 10) if scale * factor >= rough)
        index = int(low // step)
        ticks = [round(index * step, 6)]
        while ticks[-1] < high or len(ticks) < 2:
            index += 1
            ticks.append(round(index * step, 6))
        return ticks

    def _plot_rect(self, ticks):
        metrics = self.fontMetrics()
        widest_tick = max(metrics.horizontalAdvance(format_number(tick)) for tick in ticks)
        left = CHART_PADDING + widest_tick + 8
        end_label = metrics.horizontalAdvance(format_euro(self.history[-1][1]))
        right = end_label + 18 + CHART_PADDING
        top = metrics.height() + 2 * CHART_PADDING + 6
        bottom = metrics.height() + CHART_PADDING + 8
        return QtCore.QRect(left, top, self.width() - left - right, self.height() - top - bottom)

    def _point(self, plot, ticks, index):
        price = self.history[index][1]
        x = plot.left() + plot.width() * index / (len(self.history) - 1)
        y = plot.bottom() - plot.height() * (price - ticks[0]) / (ticks[-1] - ticks[0])
        return QtCore.QPointF(x, y)

    @override
    def mouseMoveEvent(self, event):
        if not self.history:
            return
        plot = self._plot_rect(self.ticks())
        ratio = (event.position().x() - plot.left()) / max(plot.width(), 1)
        index = round(max(0.0, min(1.0, ratio)) * (len(self.history) - 1))
        if index != self.hover_index:
            self.hover_index = index
            self.update()

    @override
    def leaveEvent(self, _event):
        self.hover_index = None
        self.update()

    @override
    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = self.palette().color(QPalette.ColorRole.Base)
        text = self.palette().color(QPalette.ColorRole.Text)
        muted = blend(text, base, MUTED_SHARE)
        painter.setPen(blend(text, base, 0.15))
        painter.setBrush(base)
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        if not self.history:
            painter.setPen(muted)
            painter.drawText(
                self.rect(),
                QtCore.Qt.AlignmentFlag.AlignCenter,
                "Aktie wählen und „Aktienkurse“ klicken.",
            )
            return

        ticks = self.ticks()
        plot = self._plot_rect(ticks)
        points = [self._point(plot, ticks, index) for index in range(len(self.history))]
        line = CHART_LINE_DARK if base.lightnessF() < 0.5 else CHART_LINE_LIGHT
        self._draw_title(painter, text)
        self._draw_axes(painter, plot, ticks, muted, blend(text, base, 0.1))
        self._draw_line(painter, points, line, base, text)
        if self.hover_index is not None:
            self._draw_hover(painter, plot, points[self.hover_index], line, base, text, muted)

    def _draw_title(self, painter, color):
        title_font = QFont(self.font())
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(color)
        width = self.width() - 2 * CHART_PADDING
        area = QtCore.QRect(CHART_PADDING, CHART_PADDING, width, self.fontMetrics().height())
        painter.drawText(area, ALIGN_LEFT, f"{self.symbol} · Schlusskurs in €, letzte 3 Monate")
        painter.setFont(self.font())

    def _draw_axes(self, painter, plot, ticks, muted, grid):
        metrics = self.fontMetrics()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for tick in ticks:
            y = round(plot.bottom() - plot.height() * (tick - ticks[0]) / (ticks[-1] - ticks[0]))
            painter.setPen(grid)
            painter.drawLine(plot.left(), y, plot.right(), y)
            painter.setPen(muted)
            label = QtCore.QRect(0, y - metrics.height() // 2, plot.left() - 8, metrics.height())
            painter.drawText(label, ALIGN_RIGHT, format_number(tick))

        painter.setPen(muted)
        last_right = plot.left() - 20
        y = plot.bottom() + 6
        for index, (day, _price) in enumerate(self.history):
            if index and day.month == self.history[index - 1][0].month:
                continue
            x = round(plot.left() + plot.width() * index / (len(self.history) - 1))
            month = MONTHS[day.month - 1]
            if x > last_right + 12:
                painter.drawText(
                    QtCore.QRect(x, y, metrics.horizontalAdvance(month), metrics.height()),
                    ALIGN_LEFT,
                    month,
                )
                last_right = x + metrics.horizontalAdvance(month)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    def _draw_line(self, painter, points, line, base, text):
        pen = QPen(line, 2)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawPolyline(QPolygonF(points))
        self._draw_marker(painter, points[-1], line, base)

        metrics = self.fontMetrics()
        painter.setPen(text)
        painter.drawText(
            QtCore.QRectF(
                points[-1].x() + 10,
                points[-1].y() - metrics.height() / 2,
                self.width() - points[-1].x() - 10,
                metrics.height(),
            ),
            ALIGN_LEFT,
            format_euro(self.history[-1][1]),
        )

    @staticmethod
    def _draw_marker(painter, point, line, base):
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawEllipse(point, 6, 6)
        painter.setBrush(line)
        painter.drawEllipse(point, 4, 4)

    def _draw_hover(self, painter, plot, point, line, base, text, muted):
        painter.setPen(muted)
        painter.drawLine(
            QtCore.QPointF(point.x(), plot.top()), QtCore.QPointF(point.x(), plot.bottom())
        )
        self._draw_marker(painter, point, line, base)

        day, price = self.history[self.hover_index]
        value_text = format_euro(price)
        date_text = day.strftime("%d.%m.%Y")
        strong = QFont(self.font())
        strong.setBold(True)
        metrics = QFontMetrics(strong)
        widest = max(metrics.horizontalAdvance(value_text), metrics.horizontalAdvance(date_text))
        width = widest + 16
        height = 2 * metrics.height() + 10
        x = point.x() + 10
        if x + width > self.width() - CHART_PADDING:
            x = point.x() - 10 - width

        box = QtCore.QRectF(x, plot.top() + 4, width, height)
        painter.setPen(blend(text, base, 0.25))
        painter.setBrush(base)
        painter.drawRoundedRect(box, 6, 6)
        inner = box.adjusted(8, 5, -8, -5)
        painter.setFont(strong)
        painter.setPen(text)
        painter.drawText(inner, QtCore.Qt.AlignmentFlag.AlignTop, value_text)
        painter.setFont(self.font())
        painter.setPen(muted)
        painter.drawText(inner, QtCore.Qt.AlignmentFlag.AlignBottom, date_text)


class Mainwindow(QtWidgets.QMainWindow):
    def __init__(self, connection):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)
        self.connection = connection
        self.showMaximized()

        self.is_saved = True
        self.last_result = None
        self.last_calculation_id = None
        self.inherit_active = False
        self.input_text = ""
        self.background_tasks = set()
        sys.excepthook = self._report_unexpected_error
        self.credit_computed_field = None
        self.just_calculated = False
        self.showing_fraction = False

        self.status_bar = self.statusBar()
        self.status_calc_count = QtWidgets.QLabel()
        self.status_bar.addPermanentWidget(self.status_calc_count)
        self._ensure_branches()
        self._setup_history()
        self._setup_credit_tab()
        self._setup_stock_chart()
        self._setup_tab_tiles()
        self._setup_numpad()
        self._setup_it_tab()
        self._setup_finance_tab()
        self.refresh_list()
        self.settings = QSettings("JustForYou", "Rechner")
        self.base_size = 10
        self._strip_fixed_styles()
        self._build_file_menu()
        self._build_view_menu()
        self._build_settings_menu()
        self.apply_theme(self.settings.value("theme", "Hell"))
        self.apply_scale(int(self.settings.value("scale", 100)))

        self.cb_src_currency.addItems(CURRENCIES)
        self.cb_target_currency.addItems(CURRENCIES)
        self.cb_target_currency.setCurrentIndex(1)
        self.cb_stocks.addItems(STOCKS)

        self.te_eingabe.installEventFilter(self)

    @override
    def eventFilter(self, obj, event):
        if self.inherit_active and self._handle_inherit_event(obj, event):
            return True
        if (
            obj is self.te_eingabe
            and event.type() == QtCore.QEvent.Type.KeyPress
            and self.just_calculated
        ):
            text = event.text()
            if text and text.isprintable():
                self.just_calculated = False
                if text in "+-*/^×" and self.last_result is not None:
                    self._set_input("Ans" + text)
                else:
                    self._set_input(text)
                return True
        return super().eventFilter(obj, event)

    @pyqtSlot()
    def on_np_0_clicked(self): self._insert("0")
    @pyqtSlot()
    def on_np_1_clicked(self): self._insert("1")
    @pyqtSlot()
    def on_np_2_clicked(self): self._insert("2")
    @pyqtSlot()
    def on_np_3_clicked(self): self._insert("3")
    @pyqtSlot()
    def on_np_4_clicked(self): self._insert("4")
    @pyqtSlot()
    def on_np_5_clicked(self): self._insert("5")
    @pyqtSlot()
    def on_np_6_clicked(self): self._insert("6")
    @pyqtSlot()
    def on_np_7_clicked(self): self._insert("7")
    @pyqtSlot()
    def on_np_8_clicked(self): self._insert("8")
    @pyqtSlot()
    def on_np_9_clicked(self): self._insert("9")

    @pyqtSlot()
    def on_np_comma_clicked(self): self._insert(",")
    @pyqtSlot()
    def on_np_plus_clicked(self): self._insert("+", True)
    @pyqtSlot()
    def on_np_minus_clicked(self): self._insert("−", True)
    @pyqtSlot()
    def on_np_multi_clicked(self): self._insert("×", True)
    @pyqtSlot()
    def on_np_divide_clicked(self): self._insert("÷", True)
    @pyqtSlot()
    def on_np_bracket_open_clicked(self): self._insert("(")
    @pyqtSlot()
    def on_np_bracket_close_clicked(self): self._insert(")")
    @pyqtSlot()
    def on_np_ans_clicked(self): self._insert("Ans")
    @pyqtSlot()
    def on_np_minus_bracket_clicked(self):
        self.showing_fraction = False
        if self.just_calculated:
            self.just_calculated = False
            self._set_input("−Ans" if self.last_result is not None else "−")
            return
        self._set_input(self._toggled_sign(self.input_text))

    @pyqtSlot()
    def on_np_dec_frac_clicked(self):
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

    def _toggled_fraction(self, text):
        match = TRAILING_NUMBER.search(text)
        if match is None or (match.group() == "Ans" and self.last_result is None):
            return None

        before = text[: match.start()]
        token = match.group()
        if "/" in token:
            numerator, denominator = token.split("/")
            if int(denominator) == 0:
                return None
            return before + format_number(round_significant(int(numerator) / int(denominator)))

        value = self.last_result if token == "Ans" else float(token.replace(",", "."))
        negative, numerator, denominator = MathFunctions().fraction_parts(value)
        return f"{before}{'−' if negative else ''}{numerator}/{denominator}"

    @staticmethod
    def _toggled_sign(text):
        if text[-1:] in (")", "!"):
            return text
        match = TRAILING_NUMBER.search(text)
        start = match.start() if match else len(text)
        before = text[:start]
        if before.endswith(("−", "-")) and (len(before) == 1 or before[-2] in SIGN_CONTEXT):
            return before[:-1] + text[start:]
        return before + "−" + text[start:]

    def _set_input(self, text):
        self.input_text = text
        self.te_eingabe.clear()
        cursor = self.te_eingabe.textCursor()
        parts = FRACTION_IN_INPUT.split(text)
        for index in range(0, len(parts), 3):
            cursor.insertText(parts[index], QTextCharFormat())
            if index + 2 < len(parts):
                cursor.insertImage(self._fraction_image(parts[index + 1], parts[index + 2]))
        self.te_eingabe.setTextCursor(cursor)

    def _fraction_image(self, numerator, denominator):
        font = self.te_eingabe.font()
        metrics = QFontMetrics(font)
        color = self.te_eingabe.palette().color(QPalette.ColorRole.Text)
        width = stacked_fraction_width(metrics, numerator, denominator) + 1
        height = 2 * metrics.height() + 4
        ratio = self.te_eingabe.devicePixelRatioF()
        pixel_width = int(width * ratio) + 1
        pixel_height = int(height * ratio) + 1
        image = QImage(pixel_width, pixel_height, QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setFont(font)
        painter.setPen(color)
        draw_stacked_fraction(painter, metrics, 0, height // 2, numerator, denominator)
        painter.end()

        name = f"fraction_{numerator}_{denominator}_{color.name()[1:]}"
        self.te_eingabe.document().addResource(
            QTextDocument.ResourceType.ImageResource.value, QtCore.QUrl(name), image
        )
        image_format = QTextImageFormat()
        image_format.setName(name)
        image_format.setWidth(pixel_width / ratio)
        image_format.setHeight(pixel_height / ratio)
        image_format.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
        return image_format
    @pyqtSlot()
    def on_btn_potence_clicked(self): self._insert("^")
    @pyqtSlot()
    def on_btn_sqroot_clicked(self): self._insert("√")
    @pyqtSlot()
    def on_btn_faculty_clicked(self): self._insert("!")
    @pyqtSlot()
    def on_btn_prc_dazu_clicked(self): self._insert(f" {PERCENT_ADD} ", True)
    @pyqtSlot()
    def on_btn_prc_weg_clicked(self): self._insert(f" {PERCENT_SUBTRACT} ", True)
    @pyqtSlot()
    def on_btn_prc_davon_clicked(self): self._insert(f" {PERCENT_OF} ", True)
    @pyqtSlot()
    def on_btn_prc_satz_clicked(self): self._insert(f" {PERCENT_RATE} ", True)
    @pyqtSlot()
    def on_btn_br_net_clicked(self): self._insert(f" {GROSS_FROM_NET} ", True)
    @pyqtSlot()
    def on_btn_net_br_clicked(self): self._insert(f" {NET_FROM_GROSS} ", True)

    @pyqtSlot()
    def on_np_clear_clicked(self):
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input("")

    @pyqtSlot()
    def on_np_back_clicked(self):
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input(self.input_text[:-1])

    @pyqtSlot()
    def on_np_inherit_clicked(self):
        if self.inherit_active:
            self._end_inherit("Übernehmen abgebrochen.")
            return

        if self.last_result is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Es gibt noch kein Ergebnis zum Übernehmen."
            )
            return

        self.inherit_active = True
        self.np_inherit.setStyleSheet(
            f"QPushButton {{ background: {blend(TARGET_COLOR, self._base_color(), 0.25).name()}; "
            f"border: 2px solid {TARGET_COLOR.name()}; border-radius: 4px; }}"
        )
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.CrossCursor)
        QtWidgets.QApplication.instance().installEventFilter(self)
        self.status_bar.showMessage(
            f"Ergebnis {format_number(self.last_result)}: "
            "Klicke auf das Feld, das es erhalten soll. Esc bricht ab."
        )

    @staticmethod
    def _base_color():
        return QtWidgets.QApplication.palette().color(QPalette.ColorRole.Base)

    def _end_inherit(self, message):
        self.inherit_active = False
        self.np_inherit.setStyleSheet("")
        QtWidgets.QApplication.restoreOverrideCursor()
        QtWidgets.QApplication.instance().removeEventFilter(self)
        self.status_bar.showMessage(message, STATUS_MESSAGE_TIME)

    def _handle_inherit_event(self, obj, event):
        kind = event.type()
        if kind in (QtCore.QEvent.Type.ShortcutOverride, QtCore.QEvent.Type.KeyPress):
            if event.key() != QtCore.Qt.Key.Key_Escape:
                return False
            if kind == QtCore.QEvent.Type.KeyPress:
                self._end_inherit("Übernehmen abgebrochen.")
            else:
                event.accept()
            return True

        if kind == QtCore.QEvent.Type.MouseButtonPress and isinstance(obj, QtWidgets.QWidget):
            target = self._inherit_target(obj)
            if target is not None:
                self._inherit_into(target)
                return True
        return False

    def _inherit_target(self, widget):
        parent = widget.parent()
        if isinstance(parent, QtWidgets.QAbstractSpinBox) or parent is self.te_grades:
            widget = parent
        if isinstance(widget, QtWidgets.QAbstractSpinBox) or widget is self.te_grades:
            return widget
        return None

    def _inherit_problem(self, field, value):
        if field is self.te_grades:
            if value != int(value) or not MIN_POINTS <= value <= MAX_POINTS:
                return f"Notenpunkte müssen ganze Zahlen von {MIN_POINTS} bis {MAX_POINTS} sein."
            return None
        if field.isReadOnly() or not field.isEnabled():
            return "Dieses Feld kann keinen Wert übernehmen. Bitte ein anderes anklicken."
        if isinstance(field, QtWidgets.QSpinBox) and value != int(value):
            return "Dieses Feld erlaubt nur ganze Zahlen. Bitte ein anderes anklicken."
        if not field.minimum() <= value <= field.maximum():
            return (
                f"Erlaubt sind Werte von {format_number(field.minimum())} "
                f"bis {format_number(field.maximum())}. Bitte ein anderes Feld anklicken."
            )
        return None

    def _inherit_into(self, field):
        value = self.last_result
        problem = self._inherit_problem(field, value)
        if problem:
            self.status_bar.showMessage(problem)
            return

        if field is self.te_grades:
            existing = field.toPlainText().strip()
            field.setPlainText(f"{existing}, {int(value)}" if existing else str(int(value)))
        elif isinstance(field, QtWidgets.QSpinBox):
            field.setValue(int(value))
        else:
            field.setValue(value)
        self._mark_side_calculation()
        self._end_inherit("Ergebnis übernommen.")
        field.setFocus()

    def _mark_side_calculation(self):
        if self.last_calculation_id is None:
            return
        cur = self.connection.cursor()
        cur.execute(
            "UPDATE CALCULATIONS SET calculation = ? || calculation "
            "WHERE id = ? AND calculation NOT LIKE ?;",
            (NR_PREFIX, self.last_calculation_id, NR_PREFIX + "%"),
        )
        self.connection.commit()
        self.refresh_list()

    def _calculate_expression(self, expression):
        rechner = BasicCalculator()
        for operator in PERCENT_OPERATORS:
            if operator in expression:
                first, second = expression.split(operator, 1)
                result = PercentCalculator().calculate(
                    operator,
                    rechner.calculate(first).value,
                    rechner.calculate(second).value,
                )
                return result, BRANCH_PERCENT
        return rechner.calculate(expression), BRANCH_BASIC

    @staticmethod
    def _result_text(result):
        text = format_euro(result.value) if result.unit == "€" else format_number(result.value)
        if result.unit and result.unit != "€":
            text += f" {result.unit}"
        if result.detail:
            text += f" ({result.detail})"
        return text

    @pyqtSlot()
    def on_np_exec_clicked(self):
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
            expression_calc = expression.replace("Ans", f"({self.last_result})")
            answer = format_number(self.last_result)
            answer = f"({answer})" if self.last_result < 0 else answer
            expression = expression.replace("Ans", answer)
        else:
            expression_calc = expression

        expression_calc = expression_calc.replace("(-)", "-")

        try:
            result, branch = self._calculate_expression(expression_calc)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        result_text = self._result_text(result)
        self._set_input(f"{self.input_text}\n= {result_text}")
        self.last_result = result.value
        self.just_calculated = True
        self.showing_fraction = False

        self._save_calculation(expression, result_text, branch)

    @pyqtSlot()
    def on_np_fraction_clicked(self):
        self._set_input(self.input_text + "[/]")

    def _toggle_result_fraction(self):
        if self.last_result is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Es gibt noch kein Ergebnis zum Umwandeln."
            )
            return

        if self.showing_fraction:
            self._set_input("= " + format_number(self.last_result))
            self.showing_fraction = False
            self.just_calculated = True
            return

        try:
            negative, numerator, denominator = MathFunctions().fraction_parts(self.last_result)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        whole = numerator // denominator
        remainder = numerator % denominator
        sign = "-" if negative else ""
        decimal_text = format_number(self.last_result)

        if remainder == 0 or whole == 0:
            fraction_text = f"{sign}{numerator}/{denominator}"
        else:
            fraction_text = f"{sign}{whole} {remainder}/{denominator}"

        self._set_input(f"{decimal_text} = {fraction_text}")
        self.showing_fraction = True
        self.just_calculated = True
        self._save_calculation(decimal_text, fraction_text, BRANCH_BASIC)


    @pyqtSlot()
    def on_btn_grades_clicked(self):
        calculator = GradeCalculator()
        expression = self.te_grades.toPlainText()
        try:
            calculator.read_grades_from_string(expression)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        result = calculator.get_average()
        points = calculator.get_recommended_points()
        grade = calculator.get_recommended_grade()
        recommendation = f"{points} Punkte (Note {grade})"
        self.sb_grades_count.setValue(calculator.get_count())
        self.dsb_grades_avg.setValue(result)
        self.le_grades_recommendation.setText(recommendation)
        self._save_calculation(
            expression, f"{format_cents(result)}, Empfehlung {recommendation}", BRANCH_GRADES
        )

    @pyqtSlot()
    def on_btn_credits_clicked(self):
        is_final = self.cb_zielrate_2.isChecked()
        values = {row[0]: row[0].value() or None for row in self._active_credit_rows()}
        if None not in values.values() and self.credit_computed_field in values:
            values[self.credit_computed_field] = None

        rechner = CreditCalculator()
        try:
            result = rechner.calculate(
                values[self.dsb_kreditbetrag_2],
                values[self.dsb_zinssatz_2],
                values[self.sb_laufzeit_2],
                values[self.dsb_ratenhoehe_2],
                is_final,
                values.get(self.dsb_zielrate_2),
            )
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        field = {
            "Kreditbetrag": self.dsb_kreditbetrag_2,
            "Zinssatz": self.dsb_zinssatz_2,
            "Laufzeit": self.sb_laufzeit_2,
            "Ratenkredit": self.dsb_ratenhoehe_2,
            "Zielrate": self.dsb_zielrate_2,
        }[result.expression]
        if not 0 <= result.value <= field.maximum():
            QtWidgets.QMessageBox.warning(
                self, "Fehler", "Mit diesen Werten gibt es kein sinnvolles Ergebnis."
            )
            return

        field.setValue(int(result.value) if field is self.sb_laufzeit_2 else result.value)
        self.credit_computed_field = field
        self.credit_computed_value = field.value()
        self._finish_credit(rechner, result.expression, is_final)
        self._update_credit_state()

    def _setup_stock_chart(self):
        self.stock_chart = StockChart(self.widget_stock_chart)
        layout = QtWidgets.QVBoxLayout(self.widget_stock_chart)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stock_chart)

    def _setup_numpad(self):
        self.numpad_labels = []
        for name, symbol, caption in NUMPAD_KEYS:
            button = getattr(self, name)
            button.setText("")
            button.setAccessibleName(caption)
            symbol_label = QtWidgets.QLabel(symbol, button)
            caption_label = QtWidgets.QLabel(caption, button)
            column = QtWidgets.QVBoxLayout(button)
            column.setSpacing(0)
            column.addStretch(1)
            for label in (symbol_label, caption_label):
                label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                label.setStyleSheet("background: transparent;")
                column.addWidget(label)
            column.addStretch(1)
            self.numpad_labels.append((symbol_label, caption_label))

    def _scale_numpad(self, percent):
        size = self.base_size * percent / 100
        key_font = QFont(QtWidgets.QApplication.font())
        key_font.setPointSizeF(size * NUMPAD_KEY_SCALE)
        caption_font = QFont(QtWidgets.QApplication.font())
        caption_font.setPointSizeF(size * NUMPAD_CAPTION_SCALE)
        for button in self.findChildren(QtWidgets.QPushButton):
            if button.objectName().startswith("np_"):
                button.setFont(key_font)
        for symbol_label, caption_label in self.numpad_labels:
            symbol_label.setFont(key_font)
            caption_label.setFont(caption_font)

    def _setup_tab_tiles(self):
        self.tab_tiles = []
        self.tile_titles = {}
        for name, symbol, title, example in TAB_TILES:
            button = getattr(self, name)
            button.setText("")
            button.setAccessibleName(title)
            badge = QtWidgets.QLabel(symbol, button)
            badge.setFixedSize(BADGE_SIZE, BADGE_SIZE)
            badge.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            title_label = QtWidgets.QLabel(title, button)
            example_label = QtWidgets.QLabel(example, button)
            for label in (badge, title_label, example_label):
                label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)

            texts = QtWidgets.QVBoxLayout()
            texts.setSpacing(0)
            texts.addWidget(title_label)
            texts.addWidget(example_label)
            layout = QtWidgets.QHBoxLayout(button)
            layout.setContentsMargins(10, 6, 10, 6)
            layout.setSpacing(10)
            layout.addWidget(badge)
            layout.addLayout(texts, 1)
            self.tab_tiles.append((button, badge, title_label, example_label))
            self.tile_titles[button] = title_label

    def _style_tiles(self):
        palette = QtWidgets.QApplication.palette()
        base = palette.color(QPalette.ColorRole.Base)
        text = palette.color(QPalette.ColorRole.Text)
        border = blend(text, base, 0.18).name()
        hover = blend(TARGET_COLOR, base, 0.1).name()
        pressed = blend(TARGET_COLOR, base, 0.22).name()
        muted = blend(text, base, MUTED_SHARE).name()
        faint = blend(text, base, 0.08).name()
        button_style = (
            f"QPushButton {{ background: {base.name()}; border: 1px solid {border}; "
            "border-radius: 8px; }"
            f"QPushButton:hover {{ background: {hover}; border-color: {TARGET_COLOR.name()}; }}"
            f"QPushButton:pressed {{ background: {pressed}; }}"
            f"QPushButton:disabled {{ background: {faint}; border-color: {faint}; }}"
            f"QPushButton:checked {{ background: {pressed}; "
            f"border: 2px solid {TARGET_COLOR.name()}; }}"
        )
        badge_style = (
            f"QLabel {{ background: {blend(TARGET_COLOR, base, 0.18).name()}; "
            f"color: {blend(TARGET_COLOR, text, 0.7).name()}; "
            f"border-radius: {BADGE_SIZE // 2}px; font-weight: 700; }}"
            f"QLabel:disabled {{ background: {base.name()}; color: {muted}; }}"
        )
        title_style = (
            "QLabel { background: transparent; font-weight: 600; }"
            f"QLabel:disabled {{ color: {muted}; }}"
        )
        example_style = f"QLabel {{ background: transparent; color: {muted}; }}"
        for button, badge, title_label, example_label in self.tab_tiles:
            button.setStyleSheet(button_style)
            badge.setStyleSheet(badge_style)
            title_label.setStyleSheet(title_style)
            example_label.setStyleSheet(example_style)
        for label in (self.label_percent_group, self.label_vat_group):
            label.setStyleSheet("font-weight: 600;")

    def _setup_credit_tab(self):
        self.credit_computed_value = 0
        self.credit_rows = (
            (self.dsb_kreditbetrag_2, self.label_state_kreditbetrag, "Kreditbetrag"),
            (self.dsb_zinssatz_2, self.label_state_zinssatz, "Zinssatz"),
            (self.dsb_zielrate_2, self.label_state_zielrate, "Zielrate"),
            (self.sb_laufzeit_2, self.label_state_laufzeit, "Laufzeit"),
            (self.dsb_ratenhoehe_2, self.label_state_ratenhoehe, "Ratenhöhe"),
        )
        for field, _label, _name in self.credit_rows:
            field.valueChanged.connect(lambda _value: self._update_credit_state())
        self.cb_zielrate_2.toggled.connect(self._final_rate_toggled)
        self.dsb_zinsen_2.setReadOnly(True)
        self.dsb_zinsen_2.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.label_state_zinsen.setText("Ergebnis")

    def _final_rate_toggled(self, checked):
        if not checked:
            self.dsb_zielrate_2.setValue(0)
        self._update_credit_state()

    def _active_credit_rows(self):
        is_final = self.cb_zielrate_2.isChecked()
        return [row for row in self.credit_rows if is_final or row[0] is not self.dsb_zielrate_2]

    def _update_credit_state(self):
        computed = self.credit_computed_field
        if computed is not None and computed.value() != self.credit_computed_value:
            computed = None
            self.credit_computed_field = None

        self.dsb_zielrate_2.setEnabled(self.cb_zielrate_2.isChecked())
        active = self._active_credit_rows()
        empty = [row for row in active if row[0].value() == 0]
        if empty:
            target = empty[0] if len(empty) == 1 else None
        else:
            target = next((row for row in active if row[0] is computed), None)

        for row in self.credit_rows:
            field, label, _name = row
            is_result = row is target and not empty
            self._lock_credit_field(field, is_result)
            if is_result:
                self._show_credit_state(field, label, "berechnet", TARGET_COLOR)
            elif row in empty and len(empty) > 1:
                self._show_credit_state(field, label, "", REQUIRED_COLOR)
            else:
                self._show_credit_state(field, label, "" if row in active else "optional", None)

        self.label_credit_hint.setText(self._credit_hint(len(active), target, bool(empty)))
        self.btn_credits.setEnabled(target is not None)
        title = "Kreditberechnung"
        if target is not None:
            title = f"{target[2]} {'' if empty else 'neu '}berechnen"
        self.tile_titles[self.btn_credits].setText(title)
        self.btn_credits.setAccessibleName(title)

    @staticmethod
    def _lock_credit_field(field, locked):
        field.setReadOnly(locked)
        symbols = QtWidgets.QAbstractSpinBox.ButtonSymbols
        field.setButtonSymbols(symbols.NoButtons if locked else symbols.UpDownArrows)

    @staticmethod
    def _show_credit_state(field, label, state, color):
        label.setText(state)
        if color is None:
            field.setPalette(QPalette())
            label.setStyleSheet("")
            return

        application_palette = QtWidgets.QApplication.palette()
        base = application_palette.color(QPalette.ColorRole.Base)
        text = application_palette.color(QPalette.ColorRole.Text)
        field_palette = QPalette()
        field_palette.setColor(QPalette.ColorRole.Base, blend(color, base, 0.25))
        field.setPalette(field_palette)
        label.setStyleSheet(f"color: {blend(color, text, 0.7).name()}; font-weight: 600;")

    @staticmethod
    def _credit_hint(field_count, target, has_empty):
        if has_empty:
            return (
                f"Fülle <b>{field_count - 1} der {field_count} Felder</b> aus. "
                "Das Feld, das auf 0 bleibt, wird berechnet."
            )
        if target is None:
            return "Alle Felder sind ausgefüllt. Setze das Feld, das berechnet werden soll, auf 0."
        return (
            f"<b>{target[2]}</b> wurde berechnet. Ändere einen Wert und berechne neu.<br>"
            "Soll ein anderes Feld berechnet werden, setze es auf 0."
        )

    def _finish_credit(self, rechner, computed, is_final):
        credit = self.dsb_kreditbetrag_2.value()
        percent = self.dsb_zinssatz_2.value()
        months = self.sb_laufzeit_2.value()
        payment = self.dsb_ratenhoehe_2.value()
        final = self.dsb_zielrate_2.value() if is_final else 0

        inputs = {
            "Kreditbetrag": f"{format_number(credit)} €",
            "Zinssatz": f"Zinsen {format_number(percent)} %",
            "Laufzeit": f"Laufzeit {months} Monate",
            "Ratenkredit": f"Rate {format_number(payment)} €",
        }
        if is_final:
            inputs["Zielrate"] = f"Zielrate {format_number(final)} €"
        task = CREDIT_TASK_PREFIX + ", ".join(
            text for name, text in inputs.items() if name != computed
        )

        if computed == "Laufzeit" and not is_final:
            final = rechner.calculate_final_installment(credit, percent, payment, months)
            interest = rechner.calculate_total_interest(credit, payment, months - 1, final)
            text = f"Laufzeit {months} Monate, Schlussrate {format_euro(final)}"
        else:
            interest = rechner.calculate_total_interest(credit, payment, months, final)
            text = {
                "Kreditbetrag": f"Kreditbetrag {format_euro(credit)}",
                "Zinssatz": f"Zinssatz {format_number(percent)} %",
                "Laufzeit": f"Laufzeit {months} Monate",
                "Ratenkredit": f"Rate {format_euro(payment)}",
                "Zielrate": f"Zielrate {format_euro(final)}",
            }[computed]

        self.dsb_zinsen_2.setValue(interest)
        self._save_calculation(
            task, f"{text}, Zinsen gesamt {format_euro(interest)}", BRANCH_CREDIT
        )

    @staticmethod
    def _credit_values(text):
        values = {}
        for part in text.split(": ", 1)[-1].split(", "):
            match = CREDIT_VALUE.match(part)
            if match:
                values[match.group(1) or "Kredit"] = float(match.group(2).replace(",", "."))
        return values

    def _load_credit_entry(self, calculation, result):
        values = self._credit_values(calculation)
        if calculation.startswith(SINGLE_REPAYMENT_PREFIX):
            self._ask_single_repayment(values["Kredit"], values["Zinsen"], int(values["Laufzeit"]))
            return

        self.credit_computed_field = None
        self.cb_zielrate_2.setChecked("Zielrate" in values or result.startswith("Zielrate"))
        self.dsb_kreditbetrag_2.setValue(values.get("Kredit", 0))
        self.dsb_zinssatz_2.setValue(values.get("Zinsen", 0))
        self.sb_laufzeit_2.setValue(int(values.get("Laufzeit", 0)))
        self.dsb_ratenhoehe_2.setValue(values.get("Rate", 0))
        self.dsb_zielrate_2.setValue(values.get("Zielrate", 0))
        self.dsb_zinsen_2.setValue(0)
        self.tabWidget.setCurrentWidget(self.tab_5)

    @pyqtSlot()
    def on_btn_currency_conversion_clicked(self):
        source = self.cb_src_currency.currentText()
        target = self.cb_target_currency.currentText()
        amount = self.dsb_src_amount.value()

        def load():
            return source, target, amount, FinanceCalculator().calculate(source, amount, target)

        self._run_in_background(load, self._show_conversion, self.btn_currency_conversion)

    def _show_conversion(self, data):
        source, target, amount, result = data
        self.dsb_target_amount.setValue(result.value)
        self._save_calculation(
            f"Währungsumrechnung: {format_number(amount)} {source}",
            f"{format_cents(result.value)} {target}",
            BRANCH_FINANCE,
        )

    def _run_in_background(self, work, on_finished, button):
        button.setEnabled(False)
        self.status_bar.showMessage("Daten werden geladen …")
        task = BackgroundTask(work, on_finished, button)
        task.signals.finished.connect(self._background_finished)
        task.signals.failed.connect(self._background_failed)
        self.background_tasks.add(task)
        QtCore.QThreadPool.globalInstance().start(task)

    def _close_background_task(self, task):
        self.background_tasks.discard(task)
        task.button.setEnabled(True)
        self.status_bar.clearMessage()

    def _background_finished(self, task, result):
        self._close_background_task(task)
        if self.connection is not None:
            task.on_finished(result)

    def _background_failed(self, task, message):
        self._close_background_task(task)
        if self.connection is not None:
            QtWidgets.QMessageBox.warning(self, "Fehler", message)

    def _report_unexpected_error(self, kind, error, trace):
        traceback.print_exception(kind, error, trace)
        self.status_bar.showMessage(f"Unerwarteter Fehler: {kind.__name__}: {error}")

    @pyqtSlot()
    def on_btn_conversion_change_clicked(self):
        source = self.cb_src_currency.currentIndex()
        self.cb_src_currency.setCurrentIndex(self.cb_target_currency.currentIndex())
        self.cb_target_currency.setCurrentIndex(source)

    @pyqtSlot()
    def on_btn_stocks_clicked(self):
        symbol = self.cb_stocks.currentText()

        def load():
            rechner = FinanceCalculator()
            return symbol, rechner.get_stock_quote(symbol), rechner.get_stock_history(symbol)

        self._run_in_background(load, self._show_stock, self.btn_stocks)

    def _show_stock(self, data):
        symbol, result, history = data
        self.stock_chart.set_history(symbol, history)
        self._save_calculation(result.expression, self._result_text(result), BRANCH_FINANCE)

    @pyqtSlot()
    def on_btn_credit_2_clicked(self):
        is_video = self.btn_it_video.isChecked()
        depth = self.spinBox_2.value()
        width = self.spinBox_3.value()
        height = self.spinBox_4.value()
        fps = self.spinBox_5.value() if is_video else 1
        seconds = self.spinBox_6.value() if is_video else 1
        rechner = ITCalculator()
        try:
            size = rechner.calculate_memory(depth, width, height, fps, seconds)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        binary, binary_unit = rechner.binary_size(size)
        decimal, decimal_unit = rechner.decimal_size(size)
        if max(binary, decimal) > self.doubleSpinBox_4.maximum():
            QtWidgets.QMessageBox.warning(
                self, "Fehler", "Das Ergebnis ist zu groß für die Anzeige."
            )
            return

        self.doubleSpinBox_4.setSuffix(f" {binary_unit}")
        self.doubleSpinBox_4.setValue(binary)
        self.doubleSpinBox_5.setSuffix(f" {decimal_unit}")
        self.doubleSpinBox_5.setValue(decimal)

        task = f"{depth} Bit, {width} × {height} Pixel"
        task = f"Video: {task}, {fps} FPS, {seconds} s" if is_video else f"Bild: {task}"
        self._save_calculation(
            task,
            f"{format_number(round_significant(decimal))} {decimal_unit}; "
            f"{format_number(round_significant(binary))} {binary_unit}",
            BRANCH_IT,
        )

    def _setup_finance_tab(self):
        self.dsb_target_amount.setReadOnly(True)
        self.dsb_target_amount.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.dsb_src_amount.valueChanged.connect(lambda _value: self.dsb_target_amount.setValue(0))
        for box in (self.cb_src_currency, self.cb_target_currency):
            box.currentIndexChanged.connect(lambda _index: self.dsb_target_amount.setValue(0))

    def _setup_it_tab(self):
        for button in (self.btn_it_image, self.btn_it_video):
            button.setCheckable(True)
            button.setAutoExclusive(True)
        self.btn_it_image.setChecked(True)
        self.btn_it_video.toggled.connect(self._update_it_mode)
        inputs = (self.spinBox_2, self.spinBox_3, self.spinBox_4, self.spinBox_5, self.spinBox_6)
        for field in inputs:
            field.valueChanged.connect(lambda _value: self._clear_it_result())
        for field in (self.doubleSpinBox_4, self.doubleSpinBox_5):
            field.setReadOnly(True)
            field.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._update_it_mode()

    def _update_it_mode(self, _checked=False):
        is_video = self.btn_it_video.isChecked()
        for widget in (self.label_8, self.spinBox_5, self.label_10, self.spinBox_6):
            widget.setVisible(is_video)
        title = "Videogröße berechnen" if is_video else "Bildgröße berechnen"
        self.tile_titles[self.btn_credit_2].setText(title)
        self.btn_credit_2.setAccessibleName(title)
        self._clear_it_result()

    def _clear_it_result(self):
        self.doubleSpinBox_4.setSuffix(" MiB")
        self.doubleSpinBox_4.setValue(0)
        self.doubleSpinBox_5.setSuffix(" MB")
        self.doubleSpinBox_5.setValue(0)

    def _show_tab(self, tab):
        self.tabWidget.setCurrentWidget(tab)

    @pyqtSlot()
    def on_action_prozent_triggered(self): self._show_tab(self.tab_3)
    @pyqtSlot()
    def on_action_noten_triggered(self): self._show_tab(self.tab_6)
    @pyqtSlot()
    def on_action_it_triggered(self): self._show_tab(self.tab_4)
    @pyqtSlot()
    def on_action_finanz_triggered(self): self._show_tab(self.tab_2)
    @pyqtSlot()
    def on_action_speichern_triggered(self): self.save()

    def _ask_primes(self):
        title = "Primzahlen"
        lower, ok = QtWidgets.QInputDialog.getInt(self, title, "Untergrenze", 0, 0, 1000000)
        if not ok:
            return
        upper, ok = QtWidgets.QInputDialog.getInt(self, title, "Obergrenze", 100, 0, 1000000)
        if not ok:
            return

        try:
            result = MathFunctions().primes(lower, upper)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        shown = result.detail
        if len(shown) > MAX_INPUT_DISPLAY:
            shown = shown[:MAX_INPUT_DISPLAY].rsplit(", ", 1)[0] + " …"
        count = format_number(result.value)
        self._set_input(f"{result.expression} ({count} Treffer):\n{shown}")
        self.just_calculated = True
        self.showing_fraction = False
        self._save_calculation(result.expression, result.detail, BRANCH_BASIC)

    def _ask_single_repayment(self, credit=1000, percent=5, months=12):
        title = "Einmalige Rückzahlung"
        credit, ok = QtWidgets.QInputDialog.getDouble(
            self, title, "Kreditbetrag [€]", credit, 0.01, 999999999999.99, 2
        )
        if not ok:
            return
        percent, ok = QtWidgets.QInputDialog.getDouble(
            self, title, "Zinssatz [% p. a.]", percent, 0, 999.99, 2
        )
        if not ok:
            return
        months, ok = QtWidgets.QInputDialog.getInt(
            self, title, "Laufzeit [Monate]", months, 1, 1200
        )
        if not ok:
            return

        try:
            result = CreditCalculator().calculate_single_repayment(credit, percent, months)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        self._save_calculation(
            f"Einmalige Rückzahlung: {format_number(credit)} €, "
            f"Zinsen {format_number(percent)} %, Laufzeit {months} Monate",
            self._result_text(result),
            BRANCH_CREDIT,
        )

    def _ensure_branches(self):
        cur = self.connection.cursor()
        cur.executemany("INSERT OR IGNORE INTO REF_BRANCHES (id, branch) VALUES (?, ?);", BRANCHES)
        self.connection.commit()

    def _build_file_menu(self):
        self.actionPotenz.triggered.connect(lambda: self._insert("^"))
        self.actionQuadratwurzel.triggered.connect(lambda: self._insert("√"))
        self.actionFakult_t_n.triggered.connect(lambda: self._insert("!"))
        self.actionUmwandlung_Dezimalbruch.triggered.connect(self.on_np_dec_frac_clicked)
        self.actionPrimzahlen_zwischen_Grenzwerten.triggered.connect(self._ask_primes)
        self.actionKredit_mit_einmaliger_R_ckzahlung.triggered.connect(
            lambda: self._ask_single_repayment()
        )
        self.menu_datei.addSeparator()
        clear = QAction("Ergebnisliste löschen", self)
        clear.triggered.connect(self._clear_history)
        self.menu_datei.addAction(clear)
        leave = QAction("Beenden", self)
        leave.triggered.connect(self.close)
        self.menu_datei.addAction(leave)

    def _clear_history(self):
        answer = QtWidgets.QMessageBox.question(
            self, "Ergebnisliste löschen", "Soll die gesamte Ergebnisliste gelöscht werden?"
        )
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        cur = self.connection.cursor()
        cur.execute("DELETE FROM CALCULATIONS;")
        self.connection.commit()
        self.last_calculation_id = None
        self.refresh_list()


    def _save_calculation(self, expression: str, value: str, branch_id : int):
        try:
            cur = self.connection.cursor()
            cur.execute(
                "INSERT INTO CALCULATIONS (calculation, result, branch_id) "
                "VALUES (?, ?, ?);",
                (expression, value, branch_id),
            )
            self.connection.commit()
            self.last_calculation_id = cur.lastrowid
        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self, "Fehler", f"Speichern in der Datenbank fehlgeschlagen:\n{e}"
            )
            return

        self._add_history_entry(expression, value, branch_id)
        self.is_saved = True

    def _insert(self, text: str, is_operator: bool = False):
        """
        Hängt Text an die Eingabe an.
        Nach einer Berechnung beginnt eine neue Rechnung:
        - Operator (+ - * / ^ ...): mit Ans starten, z. B. "Ans+5"
        - Zahl/Klammer/Funktion: alles löschen und neu beginnen
        """
        self.showing_fraction = False
        if self.just_calculated:
            self.just_calculated = False
            if is_operator and self.last_result is not None:
                self._set_input("Ans" + text)
            else:
                self._set_input(text)
        else:
            self._set_input(self.input_text + text)


    def refresh_list(self):
        cur = self.connection.cursor()

        cur.execute(
            "SELECT c.calculation, substr(c.result, 1, ?), "
            "datetime(c.created_on, 'localtime'), b.branch "
            "FROM CALCULATIONS c JOIN REF_BRANCHES b ON c.branch_id = b.id order by c.id desc;",
            (MAX_DISPLAY_LENGTH + 1,),
        )
        days = {}
        for row in cur.fetchall():
            days.setdefault(row[2][:10], []).append(row)

        self.history_model.clear()
        for position, (day, entries) in enumerate(days.items()):
            header = QStandardItem(self._day_label(day))
            header.setData(day, DAY_ROLE)
            header.setData(len(entries), COUNT_ROLE)
            for calculation, result, created_on, branch in entries:
                header.appendRow(self._history_entry(calculation, result, created_on, branch))
            self.history_model.appendRow(header)
            if self.day_states.get(day, position == 0):
                self.tv_log.expand(header.index())

        self._update_calculation_count()

    def _update_calculation_count(self):
        self.status_calc_count.setText(
            "gespeicherte Berechnungen: " + str(self.get_calculation_count())
        )

    def _add_history_entry(self, calculation, result, branch_id):
        now = datetime.now()
        day = now.strftime("%Y-%m-%d")
        header = self.history_model.item(0)
        if header is None or header.data(DAY_ROLE) != day:
            previous = header
            header = QStandardItem(self._day_label(day))
            header.setData(day, DAY_ROLE)
            header.setData(0, COUNT_ROLE)
            self.history_model.insertRow(0, header)
            self.tv_log.setExpanded(header.index(), self.day_states.get(day, True))
            if previous is not None:
                is_open = self.day_states.get(previous.data(DAY_ROLE), False)
                self.tv_log.setExpanded(previous.index(), is_open)

        entry = self._history_entry(
            calculation, result, now.strftime("%Y-%m-%d %H:%M:%S"), BRANCH_NAMES[branch_id]
        )
        header.insertRow(0, entry)
        header.setData(header.data(COUNT_ROLE) + 1, COUNT_ROLE)
        self._update_calculation_count()

    @staticmethod
    def _history_entry(calculation, result, created_on, branch):
        shortened = result
        if len(result) > MAX_DISPLAY_LENGTH:
            shortened = result[:MAX_DISPLAY_LENGTH] + " …"

        entry = QStandardItem(calculation)
        entry.setData(shortened, RESULT_ROLE)
        entry.setData(created_on[11:16], TIME_ROLE)
        entry.setData(branch, BRANCH_ROLE)
        if len(calculation) + len(result) > TOOLTIP_FROM_LENGTH:
            entry.setToolTip(f"<p>{escape(calculation)}<br><b>{escape(shortened)}</b></p>")
        return entry

    @staticmethod
    def _day_label(day):
        value = date.fromisoformat(day)
        difference = (date.today() - value).days
        if difference == 0:
            name = "Heute"
        elif difference == 1:
            name = "Gestern"
        else:
            name = WEEKDAYS[value.weekday()]
        return f"{name}, {value.strftime('%d.%m.%Y')}"

    def _history_clicked(self, index):
        if index.parent().isValid():
            self._load_history_entry(index)
        else:
            self._toggle_day(index)

    def _load_history_entry(self, index):
        calculation = index.data().removeprefix(NR_PREFIX)
        if index.data(BRANCH_ROLE) == CREDIT_BRANCH:
            self._load_credit_entry(calculation, index.data(RESULT_ROLE))
            return

        reusable = index.data(BRANCH_ROLE) in REUSABLE_BRANCHES
        if not reusable or not self._is_calculation(calculation):
            self.status_bar.showMessage(
                "Dieser Eintrag lässt sich nicht ins Rechenfeld übernehmen.", STATUS_MESSAGE_TIME
            )
            return

        self._set_input(calculation)
        self.just_calculated = False
        self.showing_fraction = False

    def _is_calculation(self, calculation):
        try:
            self._calculate_expression(calculation.replace("(-)", "-"))
        except CalculatorError:
            return False
        return True

    def _toggle_day(self, index):
        expanded = not self.tv_log.isExpanded(index)
        self.day_states[index.data(DAY_ROLE)] = expanded
        self.tv_log.setExpanded(index, expanded)

    def _setup_history(self):
        self.history_model = QStandardItemModel(self)
        self.day_states = {}
        self.tv_log.setModel(self.history_model)
        self.tv_log.setItemDelegate(HistoryDelegate(self.tv_log))
        self.tv_log.setHeaderHidden(True)
        self.tv_log.setRootIsDecorated(False)
        self.tv_log.setIndentation(0)
        self.tv_log.setExpandsOnDoubleClick(False)
        self.tv_log.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.tv_log.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.tv_log.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tv_log.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tv_log.viewport().setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.tv_log.clicked.connect(self._history_clicked)

    def _strip_fixed_styles(self):
        for b in self.findChildren(type(self.np_0)):
            if b is not self.np_exec:
                b.setStyleSheet("")
            b.setMinimumSize(24, 24)

    def _build_view_menu(self):
        menu = self.menubar.addMenu("Ansicht")
        theme_menu = menu.addMenu("Design")
        group = QActionGroup(self)
        for name in ("Hell", "Dunkel", "System"):
            a = QAction(name, self, checkable=True)
            a.triggered.connect(lambda _, n=name: self.apply_theme(n))
            group.addAction(a)
            theme_menu.addAction(a)

        scale_menu = menu.addMenu("Größe")
        for pct in (75, 100, 125, 150, 200):
            a = QAction(f"{pct} %", self)
            a.triggered.connect(lambda _, p=pct: self.apply_scale(p))
            scale_menu.addAction(a)
        scale_menu.addSeparator()
        custom = QAction("Benutzerdefiniert …", self)
        custom.triggered.connect(self.custom_scale)
        scale_menu.addAction(custom)

    def _build_settings_menu(self):
        menu = self.menubar.addMenu("Einstellungen")
        action = QAction("Passwort ändern …", self)
        action.triggered.connect(self.change_password)
        menu.addAction(action)

    @pyqtSlot()
    def change_password(self):
        dialog = ChangePassword(self.connection, self)
        dialog.exec()

    def apply_theme(self, name):
        app = QtWidgets.QApplication.instance()
        app.setStyle(QtWidgets.QStyleFactory.create("Fusion"))
        if name == "Hell":
            app.setPalette(make_palette(PALETTE_LIGHT))
        elif name == "Dunkel":
            app.setPalette(make_palette(PALETTE_DARK))
        else:
            app.setPalette(app.style().standardPalette())
        self.settings.setValue("theme", name)
        self._set_input(self.input_text)
        self._update_credit_state()
        self._style_tiles()

    def apply_scale(self, percent):
        percent = max(50, min(300, percent))
        f = QFont(QtWidgets.QApplication.instance().font())
        f.setPointSizeF(self.base_size * percent / 100)
        QtWidgets.QApplication.instance().setFont(f)
        side = int(24 * percent / 100)
        for b in self.calculatorPanel_2.findChildren(QtWidgets.QPushButton):
            b.setMinimumSize(side, side)
        self.settings.setValue("scale", percent)
        self._scale_numpad(percent)

    def custom_scale(self):
        v, ok = QtWidgets.QInputDialog.getInt(self, "Größe", "Skalierung in %:",
                                              int(self.settings.value("scale", 100)), 50, 300, 5)
        if ok:
            self.apply_scale(v)

    def save(self) -> bool:
        """Speicherlogik. Gibt True zurück, wenn erfolgreich gespeichert wurde."""
        try:
            self.connection.commit()
            self.is_saved = True
            return True
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Fehler", f"Speichern fehlgeschlagen:\n{e}")
            return False

    @override
    def closeEvent(self, event):
        if self.inherit_active:
            self._end_inherit("")

        if not CHECK_IF_UNSAVED or self.is_saved:
            self._close_db()
            event.accept()
            return

        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
        box.setWindowTitle("Ungespeicherte Berechnungen")
        box.setText("Es gibt ungespeicherte Berechnungen. Möchten Sie diese speichern?")
        box.setStandardButtons(
            QtWidgets.QMessageBox.StandardButton.Save
            | QtWidgets.QMessageBox.StandardButton.Discard
            | QtWidgets.QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QtWidgets.QMessageBox.StandardButton.Save)
        result = box.exec()

        if result == QtWidgets.QMessageBox.StandardButton.Save:
            if self.save():
                self._close_db()
                event.accept()
            else:
                event.ignore()
        elif result == QtWidgets.QMessageBox.StandardButton.Discard:
            self._close_db()
            event.accept()
        else:
            event.ignore()

    def _close_db(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def get_calculation_count(self) -> int:
        cur = self.connection.cursor()
        cur.execute("SELECT COUNT(*) FROM CALCULATIONS;")
        return cur.fetchone()[0]
