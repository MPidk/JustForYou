import re
import sys
import traceback
from datetime import date, datetime
from html import escape
from pathlib import Path
from typing import override

from config import PALETTE_DARK, PALETTE_LIGHT
from PyQt6 import QtCore, QtWidgets, uic
from PyQt6.QtCore import QSettings, pyqtSlot
from PyQt6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QImage,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPolygon,
    QPolygonF,
    QShortcut,
    QStandardItem,
    QStandardItemModel,
    QTextCharFormat,
    QTextDocument,
    QTextImageFormat,
)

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
from mainwindow import theme
from modulregister.registry import MOD_CREDIT, MOD_FINANCE, MOD_GRADES, MOD_IT, import_all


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
MODULE_WIDGETS = {
    MOD_CREDIT: ("tab_credit", ("menu_new_credit",)),
    MOD_FINANCE: ("tab_finance", ("act_new_finance",)),
    MOD_GRADES: ("tab_grades", ("act_new_grades",)),
    MOD_IT: ("tab_it", ("act_new_it",)),
}
CREDIT_TASK_PREFIX = "Ratenkredit: "
SINGLE_REPAYMENT_PREFIX = "Einmalige Rückzahlung: "
CREDIT_VALUE = re.compile(r"(?:(Zinsen|Laufzeit|Rate|Zielrate) )?([0-9]+(?:,[0-9]+)?) ")
STATUS_MESSAGE_TIME = 4000
CHART_LINE_LIGHT = QColor("#2A78D6")
CHART_LINE_DARK = QColor("#3987E5")
CHART_PADDING = 12
CHART_TICK_COUNT = 4
MONTHS = ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
SIGN_CONTEXT = "(+−-×*÷/^√ "
TRAILING_NUMBER = re.compile(r"(?:[0-9]+/[0-9]+|[0-9]+(?:,[0-9]*)?|Ans)$")
CREDIT_BUTTON_TEXT = "Kredit berechnen"
BASE_FONT_SIZE = 10
SPIN_TEXT_MARGIN = 6
SCALES = (75, 100, 125, 150, 200)
MIN_SCALE = 50
MAX_SCALE = 300
KEY_ROLES = ("digit", "op", "func")
KEY_MIN = 52
KEY_MAX = 96
KEY_GAP_SHARE = 0.19
SEGMENT_FAMILY = "DSEG7 Classic"
SEGMENT_CHARS = "0123456789,."
SEGMENT_TEXT = re.compile(r"[0-9,.]+|[^0-9,.]+")
RESULT_PREFIX = "= "
DISPLAY_MIN_FONT = 28
DISPLAY_MAX_FONT = 80
DISPLAY_KEY_SHARE = 0.75
EXPRESSION_SHARE = 0.42
EXPRESSION_MIN_FONT = 14
FRACTION_PART_SHARE = 0.58
DISPLAY_SLACK = 4
DISPLAY_KEY_RESERVE = 1.25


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
    def __init__(self, connection, modules=None):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)
        self.keypad_keys = [
            button
            for button in self.frm_calc_body.findChildren(QtWidgets.QPushButton)
            if button.property("role") in KEY_ROLES
        ]
        self.key_size = None
        self.base_sizes = self._fixed_sizes()
        self.connection = connection
        self.modules = import_all() if modules is None else modules
        self.showMaximized()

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
        self._setup_it_tab()
        self._setup_finance_tab()
        self.refresh_list()
        self.settings = QSettings("JustForYou", "Rechner")
        self.theme_name = self._stored_theme()
        self.scale = self._stored_scale()
        self._build_file_menu()
        self._build_view_menu()
        self._build_settings_menu()
        self._update_credit_state()
        self._setup_display()
        QtWidgets.QApplication.instance().setStyle(QtWidgets.QStyleFactory.create("Fusion"))
        theme.load_fonts()
        self._refresh_style()

        if MOD_FINANCE in self.modules:
            finance = self.modules[MOD_FINANCE]
            self.cmb_fx_source_currency.addItems(finance.CURRENCIES)
            self.cmb_fx_target_currency.addItems(finance.CURRENCIES)
            self.cmb_fx_target_currency.setCurrentIndex(1)
            self.cmb_stock_symbol.addItems(finance.STOCKS)
        self._hide_missing_modules()
        self._setup_keyboard()
        self.te_calc_display.installEventFilter(self)
        self.centralWidget().installEventFilter(self)

    def _setup_display(self):
        option = self.te_calc_display.document().defaultTextOption()
        option.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.te_calc_display.document().setDefaultTextOption(option)
        self.fit_timer = QtCore.QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.setInterval(0)
        self.fit_timer.timeout.connect(self._fit_calculator)
        expanding = QtWidgets.QSizePolicy.Policy.Expanding
        for button in self.keypad_keys:
            button.setSizePolicy(expanding, expanding)

    def _calculator_space(self):
        """Breite und Höhe, die das Rechnergehäuse für Tasten und Display hat."""
        main = self.lay_main
        outer = main.contentsMargins()
        central = self.centralWidget()
        spacing = (main.count() - 1) * main.spacing()
        width = central.width() - outer.left() - outer.right() - spacing
        stretch = [main.stretch(index) for index in range(main.count())]
        share = width * stretch[main.indexOf(self.frm_calc_body)] / sum(stretch)

        frame = self.frm_calc_body
        body = self.lay_calc_body
        inner = body.contentsMargins()
        chrome_width = frame.width() - frame.contentsRect().width() + inner.left() + inner.right()
        chrome_height = (
            frame.height()
            - frame.contentsRect().height()
            + inner.top()
            + inner.bottom()
            + 2 * body.spacing()
            + self.btn_view_theme.maximumHeight()
        )
        height = central.height() - outer.top() - outer.bottom() - chrome_height
        return share - chrome_width, height, chrome_width

    def _key_size(self, width, height):
        """Tastengröße wie clamp(): so groß, wie Fensterhöhe und Rechneranteil erlauben."""
        keypad = self.lay_calc_keypad
        columns, rows = keypad.columnCount(), keypad.rowCount()
        keypad_rows = rows + (rows - 1) * KEY_GAP_SHARE
        display = self.te_calc_display
        chrome = display.height() - display.viewport().height()
        chrome += 2 * display.document().documentMargin()
        from_width = width / (columns + (columns - 1) * KEY_GAP_SHARE)
        from_height = min(
            (height - display.minimumHeight()) / keypad_rows,
            (height - chrome) / (keypad_rows + DISPLAY_KEY_RESERVE),
        )
        key = int(min(from_width, from_height)) // 2 * 2
        smallest = theme.scaled(KEY_MIN, self.scale)
        return max(smallest, min(theme.scaled(KEY_MAX, self.scale), key))

    def _fit_calculator(self):
        width, height, chrome_width = self._calculator_space()
        key = self._key_size(width, height)
        gap = round(key * KEY_GAP_SHARE)
        keypad = self.lay_calc_keypad
        columns, rows = keypad.columnCount(), keypad.rowCount()
        display = self.te_calc_display
        display.setMaximumHeight(
            max(display.minimumHeight(), int(height) - rows * key - (rows - 1) * gap)
        )
        if key != self.key_size:
            self.key_size = key
            keypad.setHorizontalSpacing(gap)
            keypad.setVerticalSpacing(gap)
            smallest = theme.scaled(KEY_MIN, self.scale)
            for button in self.keypad_keys:
                button.setMinimumSize(smallest, smallest)
                button.setMaximumSize(key, key)
            self.frm_calc_body.setMaximumWidth(columns * key + (columns - 1) * gap + chrome_width)
            self.frm_calc_body.setStyleSheet(theme.keypad_stylesheet(key))
        self._render_display()

    def _setup_keyboard(self):
        """Tasten klicken sofort, damit schnell getippte gleiche Ziffern nicht verloren gehen."""
        self.key_shortcuts = []
        buttons = self.frm_calc_body.findChildren(QtWidgets.QPushButton)
        keys = [(button.shortcut(), button) for button in buttons]
        keys.append((QKeySequence(QtCore.Qt.Key.Key_Enter), self.btn_calc_equals))
        for sequence, button in keys:
            if sequence.isEmpty():
                continue
            button.setShortcut(QKeySequence())
            shortcut = QShortcut(sequence, self)
            shortcut.activated.connect(button.click)
            self.key_shortcuts.append(shortcut)

    def _hide_missing_modules(self):
        for key, (tab_name, entries) in MODULE_WIDGETS.items():
            if key in self.modules:
                continue
            self.tabw_modules.removeTab(self.tabw_modules.indexOf(getattr(self, tab_name)))
            for name in entries:
                entry = getattr(self, name)
                actions = [entry]
                if isinstance(entry, QtWidgets.QMenu):
                    actions = [entry.menuAction(), *entry.actions()]
                for action in actions:
                    action.setVisible(False)
                    action.setEnabled(False)

    @override
    def eventFilter(self, obj, event):
        if self.inherit_active and self._handle_inherit_event(obj, event):
            return True
        if event.type() == QtCore.QEvent.Type.Resize and obj in (
            self.centralWidget(),
            self.te_calc_display,
        ):
            self.fit_timer.start()
        if (
            obj is self.te_calc_display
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
    def on_btn_calc_0_clicked(self): self._insert("0")
    @pyqtSlot()
    def on_btn_calc_1_clicked(self): self._insert("1")
    @pyqtSlot()
    def on_btn_calc_2_clicked(self): self._insert("2")
    @pyqtSlot()
    def on_btn_calc_3_clicked(self): self._insert("3")
    @pyqtSlot()
    def on_btn_calc_4_clicked(self): self._insert("4")
    @pyqtSlot()
    def on_btn_calc_5_clicked(self): self._insert("5")
    @pyqtSlot()
    def on_btn_calc_6_clicked(self): self._insert("6")
    @pyqtSlot()
    def on_btn_calc_7_clicked(self): self._insert("7")
    @pyqtSlot()
    def on_btn_calc_8_clicked(self): self._insert("8")
    @pyqtSlot()
    def on_btn_calc_9_clicked(self): self._insert("9")

    @pyqtSlot()
    def on_btn_calc_comma_clicked(self): self._insert(",")
    @pyqtSlot()
    def on_btn_calc_add_clicked(self): self._insert("+", True)
    @pyqtSlot()
    def on_btn_calc_subtract_clicked(self): self._insert("−", True)
    @pyqtSlot()
    def on_btn_calc_multiply_clicked(self): self._insert("×", True)
    @pyqtSlot()
    def on_btn_calc_divide_clicked(self): self._insert("÷", True)
    @pyqtSlot()
    def on_btn_calc_paren_open_clicked(self): self._insert("(")
    @pyqtSlot()
    def on_btn_calc_paren_close_clicked(self): self._insert(")")
    @pyqtSlot()
    def on_btn_calc_ans_clicked(self): self._insert("Ans")
    @pyqtSlot()
    def on_btn_calc_negate_clicked(self):
        self.showing_fraction = False
        if self.just_calculated:
            self.just_calculated = False
            self._set_input("−Ans" if self.last_result is not None else "−")
            return
        self._set_input(self._toggled_sign(self.input_text))

    @pyqtSlot()
    def on_btn_calc_frac_toggle_clicked(self):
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
        self._render_display()

    def _display_lines(self):
        lines = self.input_text.split("\n")
        if len(lines) > 1:
            lines[-1] = lines[-1].removeprefix(RESULT_PREFIX)
        return lines

    def _render_display(self):
        """Rechnung klein und gedämpft oben, Ergebnis bzw. Eingabe groß darunter."""
        display = self.te_calc_display
        lines = self._display_lines()
        big, small = self._display_sizes(lines)
        palette = display.palette()
        color = palette.color(QPalette.ColorRole.Text)
        muted = blend(color, palette.color(QPalette.ColorRole.Base), MUTED_SHARE)
        smallest = theme.scaled(EXPRESSION_MIN_FONT, self.scale)
        while True:
            self._fill_display(lines, big, small, color, muted)
            fits = display.document().size().height() <= display.viewport().height()
            if fits or big <= smallest:
                break
            big = max(smallest, big - max(1, big // 10))
        self._align_display_bottom()

    def _fill_display(self, lines, big, small, color, muted):
        display = self.te_calc_display
        frame = display.document().rootFrame()
        frame_format = frame.frameFormat()
        frame_format.setTopMargin(0)
        frame.setFrameFormat(frame_format)
        display.clear()
        cursor = display.textCursor()
        for index, line in enumerate(lines):
            if index:
                cursor.insertBlock()
            if index == len(lines) - 1:
                self._insert_line(cursor, line, big, color)
            else:
                self._insert_line(cursor, line, small, muted)
        display.setTextCursor(cursor)

    def _display_sizes(self, lines):
        display = self.te_calc_display
        margin = display.document().documentMargin()
        width = display.viewport().width() - 2 * margin - DISPLAY_SLACK
        height = display.viewport().height() - 2 * margin
        key = self.key_size or theme.scaled(theme.KEY_DESIGN_SIZE, self.scale)
        smallest = theme.scaled(EXPRESSION_MIN_FONT, self.scale)
        big = round(key * DISPLAY_KEY_SHARE)
        big = max(theme.scaled(DISPLAY_MIN_FONT, self.scale), big)
        big = min(theme.scaled(DISPLAY_MAX_FONT, self.scale), big)
        small = max(smallest, round(big * EXPRESSION_SHARE))
        upper = sum(self._line_height(line, small) for line in lines[:-1])
        main_height = self._line_height(lines[-1], big)
        if upper + main_height > height:
            big = int(big * max(height - upper, 0) / main_height)
        main_width = self._line_width(lines[-1], big)
        if main_width > width:
            big = int(big * width / main_width)
        return max(smallest, big), small

    @staticmethod
    def _display_font(text, size):
        family = SEGMENT_FAMILY
        if text[0] not in SEGMENT_CHARS:
            family = QtWidgets.QApplication.font().family()
        font = QFont(family)
        font.setPixelSize(max(1, size))
        return font

    def _fraction_font(self, size):
        return self._display_font("0", round(size * FRACTION_PART_SHARE))

    def _line_height(self, line, size):
        height = QFontMetrics(self._display_font("0", size)).height()
        if FRACTION_IN_INPUT.search(line):
            part = QFontMetrics(self._fraction_font(size)).height()
            height = max(height, 2 * part + 4)
        return height

    def _line_width(self, line, size):
        width = 0.0
        parts = FRACTION_IN_INPUT.split(line)
        for index in range(0, len(parts), 3):
            for run in SEGMENT_TEXT.findall(parts[index]):
                width += QFontMetricsF(self._display_font(run, size)).horizontalAdvance(run)
            if index + 2 < len(parts):
                metrics = QFontMetrics(self._fraction_font(size))
                width += stacked_fraction_width(metrics, parts[index + 1], parts[index + 2]) + 1
        return width

    def _insert_line(self, cursor, line, size, color):
        parts = FRACTION_IN_INPUT.split(line)
        for index in range(0, len(parts), 3):
            for run in SEGMENT_TEXT.findall(parts[index]):
                text_format = QTextCharFormat()
                text_format.setFont(self._display_font(run, size))
                text_format.setForeground(color)
                cursor.insertText(run, text_format)
            if index + 2 < len(parts):
                font = self._fraction_font(size)
                cursor.insertImage(
                    self._fraction_image(parts[index + 1], parts[index + 2], font, color)
                )

    def _align_display_bottom(self):
        display = self.te_calc_display
        document = display.document()
        frame = document.rootFrame()
        frame_format = frame.frameFormat()
        free = display.viewport().height() - document.size().height()
        frame_format.setTopMargin(max(0.0, free))
        frame.setFrameFormat(frame_format)

    def _fraction_image(self, numerator, denominator, font, color):
        metrics = QFontMetrics(font)
        width = stacked_fraction_width(metrics, numerator, denominator) + 1
        height = 2 * metrics.height() + 4
        ratio = self.te_calc_display.devicePixelRatioF()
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

        name = f"fraction_{numerator}_{denominator}_{color.name()[1:]}_{font.pixelSize()}"
        self.te_calc_display.document().addResource(
            QTextDocument.ResourceType.ImageResource.value, QtCore.QUrl(name), image
        )
        image_format = QTextImageFormat()
        image_format.setName(name)
        image_format.setWidth(pixel_width / ratio)
        image_format.setHeight(pixel_height / ratio)
        image_format.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
        return image_format
    @pyqtSlot()
    def on_btn_math_power_clicked(self): self._insert("^")
    @pyqtSlot()
    def on_btn_math_sqrt_clicked(self): self._insert("√")
    @pyqtSlot()
    def on_btn_math_factorial_clicked(self): self._insert("!")
    @pyqtSlot()
    def on_btn_pct_add_clicked(self): self._insert(f" {PERCENT_ADD} ", True)
    @pyqtSlot()
    def on_btn_pct_subtract_clicked(self): self._insert(f" {PERCENT_SUBTRACT} ", True)
    @pyqtSlot()
    def on_btn_pct_of_clicked(self): self._insert(f" {PERCENT_OF} ", True)
    @pyqtSlot()
    def on_btn_pct_rate_clicked(self): self._insert(f" {PERCENT_RATE} ", True)
    @pyqtSlot()
    def on_btn_vat_net_to_gross_clicked(self): self._insert(f" {GROSS_FROM_NET} ", True)
    @pyqtSlot()
    def on_btn_vat_gross_to_net_clicked(self): self._insert(f" {NET_FROM_GROSS} ", True)

    @pyqtSlot()
    def on_btn_calc_clear_clicked(self):
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input("")

    @pyqtSlot()
    def on_btn_calc_backspace_clicked(self):
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input(self.input_text[:-1])

    @pyqtSlot()
    def on_btn_calc_transfer_clicked(self):
        if self.inherit_active:
            self._end_inherit("Übernehmen abgebrochen.")
            return

        if self.last_result is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Es gibt noch kein Ergebnis zum Übernehmen."
            )
            return

        self.inherit_active = True
        theme.restyle(self.btn_calc_transfer, "active", True)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.CrossCursor)
        QtWidgets.QApplication.instance().installEventFilter(self)
        self.status_bar.showMessage(
            f"Ergebnis {format_number(self.last_result)}: "
            "Klicke auf das Feld, das es erhalten soll. Esc bricht ab."
        )

    def _end_inherit(self, message):
        self.inherit_active = False
        theme.restyle(self.btn_calc_transfer, "active", False)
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
        if isinstance(parent, QtWidgets.QAbstractSpinBox) or parent is self.te_grades_points:
            widget = parent
        if isinstance(widget, QtWidgets.QAbstractSpinBox) or widget is self.te_grades_points:
            return widget
        return None

    def _inherit_problem(self, field, value):
        if field is self.te_grades_points:
            grades = self.modules[MOD_GRADES]
            if value != int(value) or not grades.MIN_POINTS <= value <= grades.MAX_POINTS:
                return (
                    f"Notenpunkte müssen ganze Zahlen von {grades.MIN_POINTS} "
                    f"bis {grades.MAX_POINTS} sein."
                )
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

        if field is self.te_grades_points:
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
    def on_btn_calc_equals_clicked(self):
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
    def on_btn_grades_calculate_clicked(self):
        calculator = self.modules[MOD_GRADES].GradeCalculator()
        expression = self.te_grades_points.toPlainText()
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
        self.dsb_grades_average.setValue(result)
        self.le_grades_recommendation.setText(recommendation)
        self._save_calculation(
            expression, f"{format_cents(result)}, Empfehlung {recommendation}", BRANCH_GRADES
        )

    @pyqtSlot()
    def on_btn_credit_calculate_clicked(self):
        is_final = self.chk_credit_target_rate.isChecked()
        values = {row[0]: row[0].value() or None for row in self._active_credit_rows()}
        if None not in values.values() and self.credit_computed_field in values:
            values[self.credit_computed_field] = None

        rechner = self.modules[MOD_CREDIT].CreditCalculator()
        try:
            result = rechner.calculate(
                values[self.dsb_credit_amount],
                values[self.dsb_credit_interest_rate],
                values[self.sb_credit_term],
                values[self.dsb_credit_installment],
                is_final,
                values.get(self.dsb_credit_target_rate),
            )
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        field = {
            "Kreditbetrag": self.dsb_credit_amount,
            "Zinssatz": self.dsb_credit_interest_rate,
            "Laufzeit": self.sb_credit_term,
            "Ratenkredit": self.dsb_credit_installment,
            "Zielrate": self.dsb_credit_target_rate,
        }[result.expression]
        if not 0 <= result.value <= field.maximum():
            QtWidgets.QMessageBox.warning(
                self, "Fehler", "Mit diesen Werten gibt es kein sinnvolles Ergebnis."
            )
            return

        field.setValue(int(result.value) if field is self.sb_credit_term else result.value)
        self.credit_computed_field = field
        self.credit_computed_value = field.value()
        self._finish_credit(rechner, result.expression, is_final)
        self._update_credit_state()

    def _setup_stock_chart(self):
        self.stock_chart = StockChart(self.wdg_stock_chart)
        layout = QtWidgets.QVBoxLayout(self.wdg_stock_chart)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stock_chart)

    def _setup_credit_tab(self):
        self.credit_computed_value = 0
        self.credit_rows = (
            (self.dsb_credit_amount, self.lbl_credit_amount_state, "Kreditbetrag"),
            (self.dsb_credit_interest_rate, self.lbl_credit_interest_rate_state, "Zinssatz"),
            (self.dsb_credit_target_rate, self.lbl_credit_target_rate_state, "Zielrate"),
            (self.sb_credit_term, self.lbl_credit_term_state, "Laufzeit"),
            (self.dsb_credit_installment, self.lbl_credit_installment_state, "Ratenhöhe"),
        )
        for field, _label, _name in self.credit_rows:
            field.valueChanged.connect(lambda _value: self._update_credit_state())
        self.chk_credit_target_rate.toggled.connect(self._final_rate_toggled)
        self.dsb_credit_interest.setReadOnly(True)
        self.lbl_credit_interest_state.setText("Ergebnis")

    def _final_rate_toggled(self, checked):
        if not checked:
            self.dsb_credit_target_rate.setValue(0)
        self._update_credit_state()

    def _active_credit_rows(self):
        is_final = self.chk_credit_target_rate.isChecked()
        return [
            row
            for row in self.credit_rows
            if is_final or row[0] is not self.dsb_credit_target_rate
        ]

    def _update_credit_state(self):
        computed = self.credit_computed_field
        if computed is not None and computed.value() != self.credit_computed_value:
            computed = None
            self.credit_computed_field = None

        self.dsb_credit_target_rate.setEnabled(self.chk_credit_target_rate.isChecked())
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
                self._show_credit_state(field, label, "berechnet", "", "ok")
            elif row in empty and len(empty) > 1:
                self._show_credit_state(field, label, "", "error", "")
            else:
                text = "" if row in active else "optional"
                self._show_credit_state(field, label, text, "", "")

        self.lbl_credit_hint.setText(self._credit_hint(len(active), target, bool(empty)))
        self.btn_credit_calculate.setEnabled(target is not None)
        title = CREDIT_BUTTON_TEXT
        if target is not None:
            title = f"{target[2]} {'' if empty else 'neu '}berechnen"
        self.btn_credit_calculate.setText(title)

    @staticmethod
    def _lock_credit_field(field, locked):
        field.setReadOnly(locked)
        theme.repolish(field)

    @staticmethod
    def _show_credit_state(field, label, text, field_state, label_state):
        label.setText(text)
        theme.restyle(field, "state", field_state)
        theme.restyle(label, "state", label_state)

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
        credit = self.dsb_credit_amount.value()
        percent = self.dsb_credit_interest_rate.value()
        months = self.sb_credit_term.value()
        payment = self.dsb_credit_installment.value()
        final = self.dsb_credit_target_rate.value() if is_final else 0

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

        self.dsb_credit_interest.setValue(interest)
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
        has_final = "Zielrate" in values or result.startswith("Zielrate")
        self.chk_credit_target_rate.setChecked(has_final)
        self.dsb_credit_amount.setValue(values.get("Kredit", 0))
        self.dsb_credit_interest_rate.setValue(values.get("Zinsen", 0))
        self.sb_credit_term.setValue(int(values.get("Laufzeit", 0)))
        self.dsb_credit_installment.setValue(values.get("Rate", 0))
        self.dsb_credit_target_rate.setValue(values.get("Zielrate", 0))
        self.dsb_credit_interest.setValue(0)
        self.tabw_modules.setCurrentWidget(self.tab_credit)

    @pyqtSlot()
    def on_btn_fx_convert_clicked(self):
        source = self.cmb_fx_source_currency.currentText()
        target = self.cmb_fx_target_currency.currentText()
        amount = self.dsb_fx_source_amount.value()
        rechner = self.modules[MOD_FINANCE].FinanceCalculator()

        def load():
            return source, target, amount, rechner.calculate(source, amount, target)

        self._run_in_background(load, self._show_conversion, self.btn_fx_convert)

    def _show_conversion(self, data):
        source, target, amount, result = data
        self.dsb_fx_target_amount.setValue(result.value)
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
    def on_btn_fx_swap_clicked(self):
        source = self.cmb_fx_source_currency.currentIndex()
        self.cmb_fx_source_currency.setCurrentIndex(self.cmb_fx_target_currency.currentIndex())
        self.cmb_fx_target_currency.setCurrentIndex(source)

    @pyqtSlot()
    def on_btn_stock_load_clicked(self):
        symbol = self.cmb_stock_symbol.currentText()
        rechner = self.modules[MOD_FINANCE].FinanceCalculator()

        def load():
            return symbol, rechner.get_stock_quote(symbol), rechner.get_stock_history(symbol)

        self._run_in_background(load, self._show_stock, self.btn_stock_load)

    def _show_stock(self, data):
        symbol, result, history = data
        self.stock_chart.set_history(symbol, history)
        self._save_calculation(result.expression, self._result_text(result), BRANCH_FINANCE)

    @pyqtSlot()
    def on_btn_it_calculate_clicked(self):
        is_video = self.btn_it_mode_video.isChecked()
        depth = self.sb_it_color_depth.value()
        width = self.sb_it_width.value()
        height = self.sb_it_height.value()
        fps = self.sb_it_fps.value() if is_video else 1
        seconds = self.sb_it_duration.value() if is_video else 1
        rechner = self.modules[MOD_IT].ITCalculator()
        try:
            size = rechner.calculate_memory(depth, width, height, fps, seconds)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        binary, binary_unit = rechner.binary_size(size)
        decimal, decimal_unit = rechner.decimal_size(size)
        if max(binary, decimal) > self.dsb_it_size_mib.maximum():
            QtWidgets.QMessageBox.warning(
                self, "Fehler", "Das Ergebnis ist zu groß für die Anzeige."
            )
            return

        self.dsb_it_size_mib.setSuffix(f" {binary_unit}")
        self.dsb_it_size_mib.setValue(binary)
        self.dsb_it_size_mb.setSuffix(f" {decimal_unit}")
        self.dsb_it_size_mb.setValue(decimal)

        task = f"{depth} Bit, {width} × {height} Pixel"
        task = f"Video: {task}, {fps} FPS, {seconds} s" if is_video else f"Bild: {task}"
        self._save_calculation(
            task,
            f"{format_number(round_significant(decimal))} {decimal_unit}; "
            f"{format_number(round_significant(binary))} {binary_unit}",
            BRANCH_IT,
        )

    def _setup_finance_tab(self):
        self.dsb_fx_target_amount.setReadOnly(True)
        self.dsb_fx_source_amount.valueChanged.connect(
            lambda _value: self.dsb_fx_target_amount.setValue(0)
        )
        for box in (self.cmb_fx_source_currency, self.cmb_fx_target_currency):
            box.currentIndexChanged.connect(lambda _index: self.dsb_fx_target_amount.setValue(0))

    def _setup_it_tab(self):
        for button in (self.btn_it_mode_image, self.btn_it_mode_video):
            button.setCheckable(True)
            button.setAutoExclusive(True)
        self.btn_it_mode_image.setChecked(True)
        self.btn_it_mode_video.toggled.connect(self._update_it_mode)
        inputs = (
            self.sb_it_color_depth,
            self.sb_it_width,
            self.sb_it_height,
            self.sb_it_fps,
            self.sb_it_duration,
        )
        for field in inputs:
            field.valueChanged.connect(lambda _value: self._clear_it_result())
        for field in (self.dsb_it_size_mib, self.dsb_it_size_mb):
            field.setReadOnly(True)
        self._update_it_mode()

    def _update_it_mode(self, _checked=False):
        is_video = self.btn_it_mode_video.isChecked()
        for widget in (self.lbl_it_fps, self.sb_it_fps, self.lbl_it_duration, self.sb_it_duration):
            widget.setVisible(is_video)
        self.btn_it_calculate.setText("Videogröße berechnen" if is_video else "Bildgröße berechnen")
        self._clear_it_result()

    def _clear_it_result(self):
        self.dsb_it_size_mib.setSuffix(" MiB")
        self.dsb_it_size_mib.setValue(0)
        self.dsb_it_size_mb.setSuffix(" MB")
        self.dsb_it_size_mb.setValue(0)

    def _show_tab(self, tab):
        self.tabw_modules.setCurrentWidget(tab)

    @pyqtSlot()
    def on_act_new_pct_triggered(self): self._show_tab(self.tab_pct)
    @pyqtSlot()
    def on_act_new_grades_triggered(self): self._show_tab(self.tab_grades)
    @pyqtSlot()
    def on_act_new_it_triggered(self): self._show_tab(self.tab_it)
    @pyqtSlot()
    def on_act_new_finance_triggered(self): self._show_tab(self.tab_finance)
    @pyqtSlot()
    def on_act_file_save_triggered(self): self.save()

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
            result = self.modules[MOD_CREDIT].CreditCalculator().calculate_single_repayment(
                credit, percent, months
            )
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
        self.act_math_power.triggered.connect(lambda: self._insert("^"))
        self.act_math_sqrt.triggered.connect(lambda: self._insert("√"))
        self.act_math_factorial.triggered.connect(lambda: self._insert("!"))
        self.act_math_frac_convert.triggered.connect(self.on_btn_calc_frac_toggle_clicked)
        self.act_math_primes.triggered.connect(self._ask_primes)
        self.act_credit_single_repayment.triggered.connect(
            lambda: self._ask_single_repayment()
        )
        self.menu_file.addSeparator()
        clear = QAction("Ergebnisliste löschen", self)
        clear.triggered.connect(self._clear_history)
        self.menu_file.addAction(clear)
        leave = QAction("Beenden", self)
        leave.triggered.connect(self.close)
        self.menu_file.addAction(leave)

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
                self.tv_calc_history.expand(header.index())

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
            self.tv_calc_history.setExpanded(header.index(), self.day_states.get(day, True))
            if previous is not None:
                is_open = self.day_states.get(previous.data(DAY_ROLE), False)
                self.tv_calc_history.setExpanded(previous.index(), is_open)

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
        if index.data(BRANCH_ROLE) == CREDIT_BRANCH and MOD_CREDIT in self.modules:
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
        expanded = not self.tv_calc_history.isExpanded(index)
        self.day_states[index.data(DAY_ROLE)] = expanded
        self.tv_calc_history.setExpanded(index, expanded)

    def _setup_history(self):
        self.history_model = QStandardItemModel(self)
        self.day_states = {}
        self.tv_calc_history.setModel(self.history_model)
        self.tv_calc_history.setItemDelegate(HistoryDelegate(self.tv_calc_history))
        self.tv_calc_history.setHeaderHidden(True)
        self.tv_calc_history.setRootIsDecorated(False)
        self.tv_calc_history.setIndentation(0)
        self.tv_calc_history.setExpandsOnDoubleClick(False)
        self.tv_calc_history.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.tv_calc_history.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.tv_calc_history.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tv_calc_history.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tv_calc_history.viewport().setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.tv_calc_history.clicked.connect(self._history_clicked)

    def _fixed_sizes(self):
        unlimited = QtCore.QSize(QtWidgets.QWIDGETSIZE_MAX, QtWidgets.QWIDGETSIZE_MAX)
        sizes = []
        for widget in self.findChildren(QtWidgets.QWidget):
            name = widget.objectName()
            if not name or name.startswith("qt_") or widget in self.keypad_keys:
                continue
            minimum, maximum = widget.minimumSize(), widget.maximumSize()
            if not minimum.isNull() or maximum != unlimited:
                sizes.append((widget, minimum, maximum))
        return sizes

    def _build_view_menu(self):
        for switch in (self.btn_view_theme, self.act_view_light):
            switch.toggled.connect(
                lambda on: self.apply_theme(theme.LIGHT if on else theme.DARK)
            )

        self.menu_view.addSeparator()
        scale_menu = self.menu_view.addMenu("Größe")
        for pct in SCALES:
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

    def _stored_theme(self):
        return theme.LIGHT if self.settings.value("theme") == theme.LIGHT else theme.DARK

    def _stored_scale(self):
        try:
            percent = int(self.settings.value("scale", 100))
        except (TypeError, ValueError):
            return 100
        return max(MIN_SCALE, min(MAX_SCALE, percent))

    def apply_theme(self, name):
        self.theme_name = theme.LIGHT if name == theme.LIGHT else theme.DARK
        self.settings.setValue("theme", self.theme_name)
        self._refresh_style()

    def apply_scale(self, percent):
        self.scale = max(MIN_SCALE, min(MAX_SCALE, percent))
        self.settings.setValue("scale", self.scale)
        self._refresh_style()

    def _refresh_style(self):
        is_light = self.theme_name == theme.LIGHT
        app = QtWidgets.QApplication.instance()
        app.setPalette(make_palette(PALETTE_LIGHT if is_light else PALETTE_DARK))
        font = QFont(app.font())
        font.setPointSizeF(BASE_FONT_SIZE * self.scale / 100)
        app.setFont(font)
        for widget, minimum, maximum in self.base_sizes:
            widget.setMinimumSize(theme.scaled_size(minimum, self.scale))
            widget.setMaximumSize(theme.scaled_size(maximum, self.scale))
        margin = theme.scaled(SPIN_TEXT_MARGIN, self.scale)
        for box in self.findChildren(QtWidgets.QAbstractSpinBox):
            box.lineEdit().setTextMargins(margin, 0, 0, 0)
        self.setProperty("theme", self.theme_name)
        self.setStyleSheet(theme.stylesheet(self.scale))
        for switch in (self.btn_view_theme, self.act_view_light):
            switch.blockSignals(True)
            switch.setChecked(is_light)
            switch.blockSignals(False)
        self.key_size = None
        self._fit_calculator()

    def custom_scale(self):
        v, ok = QtWidgets.QInputDialog.getInt(
            self, "Größe", "Skalierung in %:", self.scale, MIN_SCALE, MAX_SCALE, 5
        )
        if ok:
            self.apply_scale(v)

    def save(self) -> bool:
        """Speicherlogik. Gibt True zurück, wenn erfolgreich gespeichert wurde."""
        try:
            self.connection.commit()
            return True
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Fehler", f"Speichern fehlgeschlagen:\n{e}")
            return False

    @override
    def closeEvent(self, event):
        if self.inherit_active:
            self._end_inherit("")
        self._close_db()
        event.accept()

    def _close_db(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def get_calculation_count(self) -> int:
        cur = self.connection.cursor()
        cur.execute("SELECT COUNT(*) FROM CALCULATIONS;")
        return cur.fetchone()[0]
