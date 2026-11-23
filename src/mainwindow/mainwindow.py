import re
import sys
import traceback
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from typing import override

from config import PALETTE_DARK, PALETTE_LIGHT
from PyQt6 import QtCore, QtGui, QtWidgets, sip, uic
from PyQt6.QtCore import QSettings, pyqtSlot
from PyQt6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontDatabase,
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

from database.storage import items_from_json, items_to_json, settings_path
from db_encryption.history_lock import HistoryLock
from eingabemodul.input_panel import InputPanel
from eingabemodul.side_calculator import NR_PREFIX
from eingabemodul.widgets import SOFT_HYPHEN, ButtonGrid, confirm, make_button
from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import (
    BranchFunction,
    BranchModule,
    CalculationResult,
    CalculatorError,
    FunctionResult,
    NumberLike,
    ResultItem,
    format_euro,
    format_number,
    format_plain,
)
from grundrechner.mod_fractions import fraction_parts, fraction_to_decimal, mixed_parts
from mainwindow import theme
from mainwindow.appearance_dialog import (
    Appearance,
    AppearanceDialog,
    clamp_font_size,
    normalize_color,
    text_color_for,
)
from mainwindow.module_page import ModulePage, ModuleSwitch, make_label
from modulregister.registry import (
    MOD_CREDIT,
    MOD_FINANCE,
    MOD_GRADES,
    MOD_IT,
    MOD_MATHFUNCTIONS,
    MOD_PERCENT,
    all_branch_modules,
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
BRANCH_MATH = 7
BRANCHES = (
    (BRANCH_BASIC, "Grundrechner"),
    (BRANCH_FINANCE, "Finanzrechner"),
    (BRANCH_GRADES, "Notenrechner"),
    (BRANCH_PERCENT, "Prozentrechner"),
    (BRANCH_CREDIT, "Kreditrechner"),
    (BRANCH_IT, "IT-Rechner"),
    (BRANCH_MATH, "Mathe-Rechner"),
)
BRANCH_NAMES = dict(BRANCHES)
MODULE_BRANCHES = {
    MOD_FINANCE: BRANCH_FINANCE,
    MOD_GRADES: BRANCH_GRADES,
    MOD_PERCENT: BRANCH_PERCENT,
    MOD_CREDIT: BRANCH_CREDIT,
    MOD_IT: BRANCH_IT,
    MOD_MATHFUNCTIONS: BRANCH_MATH,
}
STOCK_FUNCTION = "aktienkurs"
SETTING_THEME = "theme"
SETTING_FONT_FAMILY = "font_family"
SETTING_FONT_SIZE = "font_size"
SETTING_BACKGROUND = "background"
SETTING_MODE = "mode/{key}"
SETTING_SPLITTER = "layout/spalten"
SETTING_CALC_COLLAPSED = "layout/rechner_eingeklappt"
SPLITTER_STRETCH = (0, 4, 5, 3)
CALC_COLUMN = 1
COLLAPSED_WIDTH = 68
SWITCH_SIZE = QtCore.QSize(52, 28)
DIM_COLOR = QColor(110, 110, 110, 150)
SIDE_MARGIN = 18
SIDE_MAX_WIDTH = 520
MODULES_MIN_WIDTH = 430
MAX_INPUT_DISPLAY = 2000
RESULT_ROLE = QtCore.Qt.ItemDataRole.UserRole
TIME_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
BRANCH_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2
COUNT_ROLE = QtCore.Qt.ItemDataRole.UserRole + 3
DAY_ROLE = QtCore.Qt.ItemDataRole.UserRole + 4
ITEMS_ROLE = QtCore.Qt.ItemDataRole.UserRole + 5
ITEM_TEXT_LIMIT = 80
RESULT_HEADERS = ("Bezeichnung", "Wert")
PLAIN_RESULT = re.compile(r"[-−]?[0-9]+(?:,[0-9]+)?(?:E[+-][0-9]+)?")
NO_VALUE_MESSAGE = "Dieser Eintrag enthält keinen Zahlenwert zum Übernehmen."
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
PAGE_SIZE = 500
FRACTION_TEXT = re.compile(r"(-?)(?:([0-9]+) )?([0-9]+)/([0-9]+)")
FRACTION_IN_INPUT = re.compile(r"(?<![0-9,.])([0-9]+)/([0-9]*)")
FRACTION_NUMERATOR = re.compile(r"(?<![0-9,./])[0-9]+$")
STATUS_MESSAGE_TIME = 4000
CHART_LINE_LIGHT = QColor("#2A78D6")
CHART_LINE_DARK = QColor("#3987E5")
CHART_PADDING = 12
CHART_TICK_COUNT = 4
CHART_MIN_HEIGHT = 160
MONTHS = ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
SIGN_CONTEXT = "(+−-×*÷/ "
TRAILING_NUMBER = re.compile(r"(?:[0-9]+/[0-9]+|[0-9]+(?:,[0-9]*)?|Ans)$")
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


def grouped(number: int) -> str:
    """Ganze Zahl mit Tausenderpunkten, z. B. 78.498."""
    return f"{number:,}".replace(",", ".")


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

    @override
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
        day_metrics = QFontMetrics(day_font)
        count = index.data(COUNT_ROLE)
        count_text = f"{count} Rechnung{'' if count == 1 else 'en'}"
        count_width = QFontMetrics(option.font).horizontalAdvance(count_text)
        day_text = index.data()
        show_count = day_metrics.horizontalAdvance(day_text) + 16 + count_width <= area.width()

        painter.setFont(day_font)
        painter.setPen(text_color)
        painter.drawText(
            area,
            ALIGN_LEFT,
            day_metrics.elidedText(day_text, QtCore.Qt.TextElideMode.ElideRight, area.width()),
        )
        if show_count:
            painter.setFont(option.font)
            painter.setPen(muted)
            painter.drawText(area, ALIGN_RIGHT, count_text)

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

    @override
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

    def clear(self):
        self.symbol = ""
        self.history = []
        self.hover_index = None
        self.setAccessibleDescription("")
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
                self.rect().adjusted(CHART_PADDING, 0, -CHART_PADDING, 0),
                QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap,
                "Noch kein Kursverlauf: Funktion „Aktienkurs“ wählen.",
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
        title = f"{self.symbol} · Schlusskurs in €, letzte 3 Monate"
        elided = QFontMetrics(title_font).elidedText(
            title, QtCore.Qt.TextElideMode.ElideRight, width
        )
        painter.drawText(area, ALIGN_LEFT, elided)
        painter.setFont(self.font())

    def _draw_axes(self, painter, plot, ticks, muted, grid):
        metrics = self.fontMetrics()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        last_label = None
        for tick in ticks:
            y = round(plot.bottom() - plot.height() * (tick - ticks[0]) / (ticks[-1] - ticks[0]))
            painter.setPen(grid)
            painter.drawLine(plot.left(), y, plot.right(), y)
            if last_label is not None and last_label - y < metrics.height():
                continue
            painter.setPen(muted)
            label = QtCore.QRect(0, y - metrics.height() // 2, plot.left() - 8, metrics.height())
            painter.drawText(label, ALIGN_RIGHT, format_number(tick))
            last_label = y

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


class VerticalLabel(QtWidgets.QLabel):
    """Beschriftung, von unten nach oben gelesen (für den eingeklappten Grundrechner)."""

    @override
    def sizeHint(self) -> QtCore.QSize:
        return super().sizeHint().transposed()

    @override
    def minimumSizeHint(self) -> QtCore.QSize:
        return super().minimumSizeHint().transposed()

    @override
    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.translate(0, self.height())
        painter.rotate(-90)
        area = QtCore.QRect(0, 0, self.height(), self.width())
        painter.drawText(area, QtCore.Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()


class DimOverlay(QtWidgets.QWidget):
    """Grauer Filter über dem ganzen Hauptfenster, solange ein Nebenfenster offen ist."""

    def __init__(self, parent: QtWidgets.QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("wdg_dim")
        self.hide()

    def cover(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        self.show()
        self.raise_()

    @override
    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), DIM_COLOR)
        painter.end()


class Mainwindow(QtWidgets.QMainWindow):
    """
    Startfenster: Modulbereich, Grundrechner und Ergebnisliste (Kap. 7.2).

    Branchenmodule kommen ausschließlich über ``modules`` (Modul-Key →
    ``BranchModule``, Reihenfolge = Reihenfolge der Seiten). Ohne Angabe
    werden alle vorhandenen Module gezeigt. Module ohne Branch-ID in
    ``MODULE_BRANCHES`` werden nicht angezeigt.
    """

    def __init__(self, connection, modules: dict[str, BranchModule] | None = None):
        super().__init__()
        uic.loadUi(str(UI_FILE), self)
        self.keypad_keys = [
            button
            for button in self.page_keypad.findChildren(QtWidgets.QPushButton)
            if button.property("role") in KEY_ROLES
        ]
        self.key_size: int | None = None
        self.connection = connection
        loaded = all_branch_modules() if modules is None else modules
        self.modules = {key: module for key, module in loaded.items() if key in MODULE_BRANCHES}
        self.showMaximized()

        self.last_result: float | None = None
        self.input_text = ""
        self.background_tasks: set[BackgroundTask] = set()
        sys.excepthook = self._report_unexpected_error
        self.just_calculated = False
        self.showing_fraction = False

        self.status_bar = self.statusBar()
        self.status_calc_count = QtWidgets.QLabel()
        self.status_bar.addPermanentWidget(self.status_calc_count)
        self.settings = QSettings(str(settings_path()), QtCore.QSettings.Format.IniFormat)
        self.pending_entries: list[tuple[str, str, int, str | None, str]] = []
        self.calculator_collapsed = False
        self._setup_columns()
        self._setup_splitter()
        self._setup_calc_pages()
        if self.connection is not None:
            self._ensure_branches()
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
        self.history_lock = HistoryLock()
        self.history_lock.unlocked.connect(self.unlock_history)
        column.addWidget(self.history_lock)
        column.addWidget(self.tv_calc_history)
        self._show_history_lock(self.connection is None)

    @staticmethod
    def _switch_button(name: str, text: str, tooltip: str) -> QtWidgets.QPushButton:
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
        Nebenrechnung als festes Fenster unter den Modulreitern (mittlere Spalte).

        Solange sie offen ist, liegt ein grauer Filter über dem Hauptfenster,
        damit klar ist, dass gerade das neue Fenster bedient wird.
        """
        area = self.stk_modules
        dialog.ensurePolished()
        dialog.adjustSize()
        hint = dialog.sizeHint()
        width = max(hint.width(), min(area.width() - 2 * SIDE_MARGIN, SIDE_MAX_WIDTH))
        corner = area.mapToGlobal(QtCore.QPoint((area.width() - width) // 2, SIDE_MARGIN))
        dialog.setGeometry(QtCore.QRect(corner, QtCore.QSize(width, hint.height())))
        self.dim_overlay.cover()
        try:
            yield
        finally:
            self.dim_overlay.hide()

    def _show_history_lock(self, locked: bool) -> None:
        self.history_lock.setVisible(locked)
        self.tv_calc_history.setVisible(not locked)

    def history_locked(self) -> bool:
        """True, solange die Ergebnisliste nicht mit dem Passwort geöffnet ist."""
        return self.connection is None

    def unlock_history(self, connection) -> None:
        """
        Ergebnisliste entsperrt: Verbindung übernehmen und die Berechnungen, die
        seit dem Start gemacht wurden, mit ihrer Uhrzeit nachtragen.
        """
        self.connection = connection
        self._ensure_branches()
        if self.pending_entries:
            self.connection.executemany(
                "INSERT INTO CALCULATIONS (calculation, result, branch_id, items, created_on) "
                "VALUES (?, ?, ?, ?, ?);",
                self.pending_entries,
            )
            self.connection.commit()
            self.pending_entries.clear()
        self.act_clear_history.setEnabled(True)
        self._show_history_lock(False)
        self.refresh_list()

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
        self.settings.setValue(SETTING_SPLITTER, self.spl_main.saveState())

    def _setup_calc_pages(self) -> None:
        """
        Das Rechnergehäuse zeigt unter der Anzeige die Tastatur, das Eingabemodul
        oder die Tabelle eines Ergebnisses mit mehreren Werten (Kap. 7.2).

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

    def _build_result_page(self) -> QtWidgets.QWidget:
        self.page_result = QtWidgets.QWidget()
        self.page_result.setObjectName("page_result")
        layout = QtWidgets.QVBoxLayout(self.page_result)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.lbl_result_title = make_label("", "section")
        self.lbl_result_title.setObjectName("lbl_result_title")
        layout.addWidget(self.lbl_result_title)
        self.tbl_result = QtWidgets.QTableWidget(0, len(RESULT_HEADERS))
        self.tbl_result.setObjectName("tbl_result")
        self.tbl_result.setHorizontalHeaderLabels(RESULT_HEADERS)
        self.tbl_result.verticalHeader().hide()
        self.tbl_result.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_result.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.tbl_result.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.tbl_result.setShowGrid(False)
        self.tbl_result.setWordWrap(True)
        self.tbl_result.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header = self.tbl_result.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(ALIGN_LEFT)
        rows = self.tbl_result.verticalHeader()
        rows.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tbl_result, 1)
        layout.addWidget(self._build_pages(), 1)
        self.grd_result_back = ButtonGrid("grd_result_back", 1)
        self.btn_result_back = make_button(
            "btn_result_back",
            "Zurück zur Tastatur",
            "tool",
            "Tabelle schließen und mit dem Grundrechner weiterrechnen",
        )
        self.btn_result_back.setAutoDefault(False)
        self.btn_result_back.clicked.connect(self.show_keypad)
        self.grd_result_back.add_button(self.btn_result_back, f"Zurück zur Tas{SOFT_HYPHEN}tatur")
        layout.addWidget(self.grd_result_back)
        return self.page_result

    def _build_pages(self) -> QtWidgets.QWidget:
        """Seitenweise Anzeige einer langen Liste (z. B. aller Primzahlen bis 1.000.000)."""
        self.frm_pages = QtWidgets.QWidget()
        self.frm_pages.setObjectName("frm_pages")
        layout = QtWidgets.QVBoxLayout(self.frm_pages)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.lbl_page = make_label("", "section")
        self.lbl_page.setObjectName("lbl_page")
        self.lbl_page.setWordWrap(True)
        layout.addWidget(self.lbl_page)
        self.te_page = QtWidgets.QPlainTextEdit()
        self.te_page.setObjectName("te_page")
        self.te_page.setReadOnly(True)
        self.te_page.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.te_page, 1)
        self.grd_pages = ButtonGrid("grd_pages", 4)
        for name, text, tip, step in (
            ("btn_page_first", "Erste Seite", "Zur ersten Seite", None),
            ("btn_page_prev", "Zurück", "Eine Seite zurück", -1),
            ("btn_page_next", "Weiter", "Eine Seite weiter", 1),
            ("btn_page_last", "Letzte Seite", "Zur letzten Seite", None),
        ):
            button = make_button(name, text, "tool", tip)
            button.setAutoDefault(False)
            button.clicked.connect(self._page_action(name, step))
            setattr(self, name, button)
            self.grd_pages.add_button(button)
        layout.addWidget(self.grd_pages)
        self.page_entries: tuple[str, ...] = ()
        self.page_label = ""
        self.page_index = 0
        self.frm_pages.hide()
        return self.frm_pages

    def _page_action(self, name: str, step: int | None) -> Callable[[], None]:
        def turn() -> None:
            if step is not None:
                self.show_page(self.page_index + step)
            elif name == "btn_page_first":
                self.show_page(0)
            else:
                self.show_page(self.page_count() - 1)

        return turn

    def page_count(self) -> int:
        return max(1, -(-len(self.page_entries) // PAGE_SIZE))

    def show_page(self, index: int) -> None:
        """Seite ``index`` (ab 0) der langen Liste zeigen; außerhalb wird begrenzt."""
        count = self.page_count()
        self.page_index = max(0, min(index, count - 1))
        start = self.page_index * PAGE_SIZE
        shown = self.page_entries[start : start + PAGE_SIZE]
        total = len(self.page_entries)
        self.lbl_page.setText(
            f"{self.page_label.upper()} · SEITE {self.page_index + 1} VON {count} · "
            f"NR. {grouped(start + 1)} BIS {grouped(start + len(shown))} VON {grouped(total)}"
        )
        self.te_page.setPlainText(", ".join(shown))
        self.te_page.verticalScrollBar().setValue(0)
        first = self.page_index == 0
        last = self.page_index == count - 1
        self.btn_page_first.setEnabled(not first)
        self.btn_page_prev.setEnabled(not first)
        self.btn_page_next.setEnabled(not last)
        self.btn_page_last.setEnabled(not last)

    def show_keypad(self) -> None:
        """Tastatur des Grundrechners zeigen (beendet keine laufende Eingabe)."""
        if self.stk_calc.currentWidget() is self.page_result:
            self._show_calc_page(self.page_keypad)

    def _show_calc_page(self, page: QtWidgets.QWidget) -> None:
        """
        Seite im Rechnergehäuse zeigen und Tasten und Display neu einpassen.

        Eingabefeld und Ergebnistabelle liegen im Grundrechner; ist er
        eingeklappt, klappt er dafür auf.
        """
        if page is not self.page_keypad and self.calculator_collapsed:
            self.set_calculator_collapsed(False)
        self._select_calc_page(page)
        self.fit_timer.start()

    def _select_calc_page(self, page: QtWidgets.QWidget) -> None:
        """Während einer Parametereingabe ist die Anzeige ausgeblendet; das Feld hat alle Höhe."""
        self.stk_calc.setCurrentWidget(page)
        self.te_calc_display.setVisible(page is not self.input_panel)

    @staticmethod
    def _paged(item: ResultItem) -> bool:
        """True für lange Listen, die gekürzt würden und deshalb seitenweise erscheinen."""
        return bool(item.entries) and len(item.text) > MAX_INPUT_DISPLAY

    def _show_result_table(self, title: str, items: Sequence[ResultItem]) -> None:
        """
        Ergebnis mit mehreren Werten als Tabelle „Bezeichnung | Wert“ unter der Anzeige.

        Eine lange Liste (``ResultItem.entries``) steht nicht gekürzt in der
        Tabelle, sondern vollständig darunter, aufgeteilt in Seiten zu
        ``PAGE_SIZE`` Einträgen.
        """
        paged = next((item for item in items if self._paged(item)), None)
        rows = [item for item in items if item is not paged]
        self.lbl_result_title.setText(title.upper())
        self.tbl_result.setRowCount(len(rows))
        for row, item in enumerate(rows):
            label = QtWidgets.QTableWidgetItem(item.label)
            value = QtWidgets.QTableWidgetItem(self._shortened(item.text))
            value.setTextAlignment(ALIGN_RIGHT)
            value.setToolTip(self._shortened(item.text, MAX_DISPLAY_LENGTH))
            self.tbl_result.setItem(row, 0, label)
            self.tbl_result.setItem(row, 1, value)
        self.tbl_result.scrollToTop()
        self.frm_pages.setVisible(paged is not None)
        self.page_entries = () if paged is None else paged.entries
        self.page_label = "" if paged is None else paged.label
        if paged is not None:
            self.show_page(0)
        self._fit_result_table()
        self._show_calc_page(self.page_result)

    def _fit_result_table(self) -> None:
        """Neben einer seitenweisen Liste ist die Tabelle nur so hoch wie ihre Zeilen."""
        table = self.tbl_result
        if self.frm_pages.isHidden():
            table.setMaximumHeight(QtWidgets.QWIDGETSIZE_MAX)
            return
        table.resizeRowsToContents()
        rows = sum(table.rowHeight(row) for row in range(table.rowCount()))
        header = table.horizontalHeader().sizeHint().height()
        table.setMaximumHeight(rows + header + 2 * table.frameWidth())

    @staticmethod
    def _shortened(text: str, limit: int = MAX_INPUT_DISPLAY) -> str:
        if len(text) <= limit:
            return text
        return text[:limit].rsplit(", ", 1)[0] + " …"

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
        """
        Breite und Höhe, die das Rechnergehäuse für Tasten und Display hat.

        Die Breite ist die, die der Splitter dem Gehäuse gerade gibt; vor dem
        ersten Layout gilt der Anteil laut ``SPLITTER_STRETCH``.
        """
        outer = self.lay_main.contentsMargins()
        central = self.centralWidget()
        splitter = self.spl_main
        share = float(splitter.sizes()[splitter.indexOf(self.frm_calc_body)])
        if share <= 0:
            handles = (splitter.count() - 2) * splitter.handleWidth()
            width = central.width() - outer.left() - outer.right() - handles
            share = width * SPLITTER_STRETCH[CALC_COLUMN] / sum(SPLITTER_STRETCH)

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

    @staticmethod
    def _keypad_extent(count: int, key: int) -> int:
        """Breite bzw. Höhe von ``count`` Tasten samt gerundeten Abständen, wie im Layout."""
        return count * key + (count - 1) * round(key * KEY_GAP_SHARE)

    def _key_size(self, width, height):
        """
        Tastengröße wie clamp(): so groß, wie Fensterhöhe und Rechneranteil erlauben.

        Die Tasten müssen samt gerundeter Abstände in die Breite passen; schon ein
        Pixel zu wenig macht eine Spalte schmaler, und Qt zeichnet sie dann eckig.
        """
        keypad = self.lay_calc_keypad
        columns, rows = keypad.columnCount(), keypad.rowCount()
        keypad_rows = rows + (rows - 1) * KEY_GAP_SHARE
        display = self.te_calc_display
        chrome = display.height() - display.viewport().height()
        chrome += 2 * display.document().documentMargin()
        from_height = min(
            (height - display.minimumHeight()) / keypad_rows,
            (height - chrome) / (keypad_rows + DISPLAY_KEY_RESERVE),
        )
        key = int(min(from_height, KEY_MAX)) // 2 * 2
        while key > KEY_MIN and self._keypad_extent(columns, key) > width:
            key -= 2
        return max(KEY_MIN, key)

    def _fit_calculator(self):
        """
        Tasten so groß wie möglich (``_key_size``), Display bekommt die restliche Höhe.

        Breiter als für die größten Tasten, die die Höhe erlaubt, wird das Gehäuse
        nicht; schmaler ziehen lässt es sich bis zur kleinsten Tastengröße. Beides
        mindestens so breit, wie das Eingabemodul ohne Abschneiden braucht (wichtig
        bei großer Schrift); ebenso bleibt die Modulspalte so breit wie ihr Inhalt.
        Während einer Parametereingabe ist das Display ausgeblendet
        (``_select_calc_page``), das Eingabemodul hat dann die ganze Höhe.
        Eingeklappt gibt es nichts einzupassen.
        """
        if self.frm_calc_body.isHidden():
            return
        keypad = self.lay_calc_keypad
        columns, rows = keypad.columnCount(), keypad.rowCount()
        width, height, chrome_width = self._calculator_space()
        widest = self._key_size(float(QtWidgets.QWIDGETSIZE_MAX), height)
        panel = self.input_panel.minimum_width()
        body = self.frm_calc_body
        maximum = max(self._keypad_extent(columns, widest), panel) + chrome_width
        minimum = max(self._keypad_extent(columns, KEY_MIN), panel) + chrome_width
        modules = max(MODULES_MIN_WIDTH, self.lay_modules.minimumSize().width())
        if (
            body.maximumWidth() != maximum
            or body.minimumWidth() != minimum
            or self.wdg_modules.minimumWidth() != modules
        ):
            body.setMinimumWidth(minimum)
            body.setMaximumWidth(maximum)
            self.wdg_modules.setMinimumWidth(modules)
            self.spl_main.refresh()
            width, height, chrome_width = self._calculator_space()
        key = self._key_size(width, height)
        gap = round(key * KEY_GAP_SHARE)
        display = self.te_calc_display
        free = int(height) - self._keypad_extent(rows, key)
        display.setMaximumHeight(max(display.minimumHeight(), free))
        if key != self.key_size:
            self.key_size = key
            keypad.setHorizontalSpacing(gap)
            keypad.setVerticalSpacing(gap)
            for button in self.keypad_keys:
                button.setMinimumSize(KEY_MIN, KEY_MIN)
                button.setMaximumSize(key, key)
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

    def _setup_modules(self) -> None:
        """Je geladenem Modul eine Seite mit den Funktionen als große Schaltflächen."""
        self.module_pages: dict[str, ModulePage] = {}
        self.module_switch = ModuleSwitch()
        self.lay_modules.insertWidget(0, self.module_switch)
        for key, module in self.modules.items():
            page = ModulePage(module, self._stored_mode(key, module))
            page.function_clicked.connect(self._page_function_clicked)
            page.mode_changed.connect(self._page_mode_changed)
            self.stk_modules.addWidget(page)
            self.module_switch.add(key, module.title)
            self.module_pages[key] = page
        if MOD_FINANCE in self.module_pages:
            self._setup_stock_chart(self.module_pages[MOD_FINANCE])
        if not self.module_pages:
            self._add_empty_page()
        self.module_switch.setVisible(bool(self.module_pages))
        self.module_switch.selected.connect(self.stk_modules.setCurrentIndex)
        self.stk_modules.currentChanged.connect(self.module_switch.set_current)
        self.stk_modules.setCurrentIndex(0)
        self.module_switch.set_current(0)

    def show_module(self, key: str) -> None:
        """Seite eines geladenen Moduls zeigen."""
        self.stk_modules.setCurrentWidget(self.module_pages[key])

    def _add_empty_page(self) -> None:
        page = QtWidgets.QWidget()
        page.setObjectName("page_no_modules")
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)
        layout.addWidget(make_label("Keine Branchenmodule", "heading"))
        layout.addWidget(
            make_label(
                "In dieser Ausgabe sind keine Branchenmodule enthalten. "
                "Der Grundrechner steht immer zur Verfügung.",
                "hint",
            )
        )
        layout.addStretch(1)
        self.stk_modules.addWidget(page)

    def _setup_stock_chart(self, page: ModulePage) -> None:
        self.wdg_stock_chart = QtWidgets.QWidget()
        self.wdg_stock_chart.setObjectName("wdg_stock_chart")
        self.wdg_stock_chart.setMinimumHeight(CHART_MIN_HEIGHT)
        self.stock_chart = StockChart(self.wdg_stock_chart)
        layout = QtWidgets.QVBoxLayout(self.wdg_stock_chart)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stock_chart)
        page.add_extra("KURSVERLAUF", self.wdg_stock_chart)

    def _module_key(self, page: object) -> str | None:
        return next((key for key, item in self.module_pages.items() if item is page), None)

    def _page_function_clicked(self, function: BranchFunction) -> None:
        key = self._module_key(self.sender())
        if key is not None:
            self.start_function(key, function)

    def _page_mode_changed(self, mode: str) -> None:
        key = self._module_key(self.sender())
        if key is None:
            return
        self.settings.setValue(SETTING_MODE.format(key=key), mode)
        self._fill_function_menu(key)

    def _stored_mode(self, key: str, module: BranchModule) -> str | None:
        if not module.modes:
            return None
        stored = self.settings.value(SETTING_MODE.format(key=key))
        return stored if stored in module.modes else module.modes[0]

    def start_function(self, key: str, function: BranchFunction) -> None:
        """
        Funktion eines Branchenmoduls starten (Kap. 7.2).

        Das Eingabemodul ersetzt im Rechnergehäuse Tastatur und Anzeige und fragt
        die Parameter ab. Eine laufende Eingabe wird dabei verworfen. Gerechnet
        wird in ``_input_finished``.
        """
        page = self.module_pages[key]
        self.show_module(key)
        button = page.buttons.get(function.key)
        if button is not None and not button.isEnabled():
            self.status_bar.showMessage(f"„{function.title}“ läuft noch.", STATUS_MESSAGE_TIME)
            return
        self.pending_function = (key, function)
        self._show_calc_page(self.input_panel)
        self._set_shortcuts_enabled(False)
        self.input_panel.start(function, self._save_side_calculation)

    def _close_input(self) -> tuple[str, BranchFunction] | None:
        pending = self.pending_function
        self.pending_function = None
        self._show_calc_page(self.page_keypad)
        self._set_shortcuts_enabled(True)
        return pending

    def _input_cancelled(self) -> None:
        """Abbruch im Eingabemodul: kein Eintrag (/T80/), zurück zur Tastatur."""
        self._close_input()
        self.status_bar.showMessage("Berechnung abgebrochen.", STATUS_MESSAGE_TIME)

    def _input_finished(self, values: list[Decimal]) -> None:
        """
        Alle Parameter sind eingegeben: rechnen und das Ergebnis zeigen.

        Ein Rechenfehler erzeugt nur eine Meldung (/M120/). Funktionen mit
        Netzwerkzugriff laufen im Hintergrund.
        """
        pending = self._close_input()
        if pending is None:
            return
        key, function = pending
        button = self.module_pages[key].buttons.get(function.key)

        def show(result: FunctionResult) -> None:
            self._show_function_result(key, function, values, result)

        if function.background:
            self._run_in_background(lambda: function.run(values), show, button)
            return
        try:
            result = function.run(values)
        except CalculatorError as error:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(error))
            return
        show(result)

    def _set_shortcuts_enabled(self, enabled: bool) -> None:
        """Während der Parametereingabe gehören die Tasten dem Eingabemodul."""
        for shortcut in self.key_shortcuts:
            shortcut.setEnabled(enabled)

    def _show_function_result(
        self,
        key: str,
        function: BranchFunction,
        values: Sequence[Decimal],
        result: FunctionResult,
    ) -> None:
        """
        Ergebnis speichern und zeigen.

        Ergebnisse mit mehreren Einzelwerten erscheinen zusätzlich als Tabelle
        statt der Tastatur; die Anzeige zeigt dann nur den wichtigsten Wert.
        Läuft gerade eine andere Eingabe, bleibt das Eingabemodul sichtbar.
        """
        self._save_calculation(
            result.task, result.result, MODULE_BRANCHES[key], self._stored_items(result)
        )
        self.last_result = float(result.value)
        if len(result.items) > 1:
            self._show_result(result.task, self._main_text(result))
            if not self.input_panel.is_active():
                self._show_result_table(function.title, result.items)
        else:
            self._show_result(result.task, result.result)
        if key == MOD_FINANCE and function.key == STOCK_FUNCTION:
            self._show_stock_history(function, values, result.extra)

    @staticmethod
    def _main_text(result: FunctionResult) -> str:
        """Text des Einzelwerts, der ``result.value`` ist (für die große Anzeige)."""
        for item in result.items:
            if item.value is not None and item.value == result.value:
                return item.text
        return format_number(result.value)

    @staticmethod
    def _stored_items(result: FunctionResult) -> tuple[ResultItem, ...]:
        """
        Einzelwerte für die Spalte ITEMS.

        Ohne Einzelwerte gilt ``value`` als einziger Wert. Lange Texte (z. B. die
        Primzahlliste) stehen schon im Ergebnistext und werden nicht doppelt
        gespeichert: ohne Zahlenwert entfällt der Eintrag, sonst bleibt nur der Wert.
        """
        items = result.items or (ResultItem("Ergebnis", result.result, result.value),)
        stored = []
        for item in items:
            if len(item.text) <= ITEM_TEXT_LIMIT:
                stored.append(item)
            elif item.value is not None:
                stored.append(ResultItem(item.label, "", item.value))
        return tuple(stored)

    def _show_result(self, task: str, result: str) -> None:
        shown = result
        if len(shown) > MAX_INPUT_DISPLAY:
            shown = shown[:MAX_INPUT_DISPLAY].rsplit(", ", 1)[0] + " …"
        self._set_input(f"{task}\n{RESULT_PREFIX}{shown}")
        self.just_calculated = True
        self.showing_fraction = False

    def _show_stock_history(
        self, function: BranchFunction, values: Sequence[Decimal], history: object
    ) -> None:
        if not isinstance(history, list) or len(history) < 2:
            self.stock_chart.clear()
            return
        symbol = function.parameter(0, []).choices[int(values[0])]
        self.stock_chart.set_history(symbol, history)

    def _save_side_calculation(self, task: str, result: str) -> None:
        """Nebenrechnung aus dem Eingabemodul; ``task`` beginnt bereits mit „NR: “."""
        self._save_calculation(task, result, BRANCH_BASIC)

    @override
    def eventFilter(self, obj, event):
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
    def on_btn_calc_fraction_clicked(self):
        """Bruchstrich nach einem ganzzahligen Zähler: 3, a/b, 4 ergibt 3/4 (/F170/)."""
        if self.just_calculated or FRACTION_NUMERATOR.search(self.input_text) is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Für einen Bruch zuerst den Zähler als ganze Zahl eingeben."
            )
            return
        self.showing_fraction = False
        self._set_input(self.input_text + "/")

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
            return before + format_number(fraction_to_decimal(int(numerator), int(denominator)))

        value = self.last_result if token == "Ans" else float(token.replace(",", "."))
        negative, numerator, denominator = fraction_parts(value)
        return f"{before}{'−' if negative else ''}{numerator}/{denominator}"

    @staticmethod
    def _toggled_sign(text):
        if text[-1:] == ")":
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
        while True:
            self._fill_display(lines, big, small, color, muted)
            fits = display.document().size().height() <= display.viewport().height()
            if fits or (big <= EXPRESSION_MIN_FONT and small <= EXPRESSION_MIN_FONT):
                break
            big = max(EXPRESSION_MIN_FONT, big - max(1, big // 10))
            small = max(EXPRESSION_MIN_FONT, min(small, round(big * EXPRESSION_SHARE)))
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
        key = self.key_size or theme.KEY_DESIGN_SIZE
        big = round(key * DISPLAY_KEY_SHARE)
        big = max(DISPLAY_MIN_FONT, big)
        big = min(DISPLAY_MAX_FONT, big)
        small = max(EXPRESSION_MIN_FONT, round(big * EXPRESSION_SHARE))
        upper = sum(self._line_height(line, small) for line in lines[:-1])
        main_height = self._line_height(lines[-1], big)
        if upper + main_height > height:
            big = int(big * max(height - upper, 0) / main_height)
        main_width = self._line_width(lines[-1], big)
        if main_width > width:
            big = int(big * width / main_width)
        return max(EXPRESSION_MIN_FONT, big), small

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
        """Inhalt unten ausrichten; passt er nicht ganz hinein, bleibt das Ergebnis sichtbar."""
        display = self.te_calc_display
        document = display.document()
        frame = document.rootFrame()
        frame_format = frame.frameFormat()
        free = display.viewport().height() - document.size().height()
        frame_format.setTopMargin(max(0.0, free))
        frame.setFrameFormat(frame_format)
        scroll = display.verticalScrollBar()
        scroll.setValue(scroll.maximum())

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
    def on_btn_calc_clear_clicked(self):
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input("")

    @pyqtSlot()
    def on_btn_calc_backspace_clicked(self):
        self.just_calculated = False
        self.showing_fraction = False
        self._set_input(self.input_text[:-1])

    @staticmethod
    def _calculate_expression(expression: str) -> CalculationResult:
        """Grundrechner: nur Grundrechenarten, Klammern und Brüche (/F170/–/F195/)."""
        return BasicCalculator().calculate(expression)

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

        result_text = format_number(result.value)
        self._set_input(f"{self.input_text}\n{RESULT_PREFIX}{result_text}")
        self.last_result = result.value
        self.just_calculated = True
        self.showing_fraction = False

        self._save_calculation(expression, result_text, BRANCH_BASIC)

    def _toggle_result_fraction(self):
        if self.last_result is None:
            QtWidgets.QMessageBox.warning(
                self, "Hinweis", "Es gibt noch kein Ergebnis zum Umwandeln."
            )
            return

        if self.showing_fraction:
            self._set_input(RESULT_PREFIX + format_number(self.last_result))
            self.showing_fraction = False
            self.just_calculated = True
            return

        try:
            negative, whole, remainder, denominator = mixed_parts(self.last_result)
        except CalculatorError as e:
            QtWidgets.QMessageBox.warning(self, "Fehler", str(e))
            return

        sign = "-" if negative else ""
        decimal_text = format_number(self.last_result)

        if remainder == 0 or whole == 0:
            fraction_text = f"{sign}{whole * denominator + remainder}/{denominator}"
        else:
            fraction_text = f"{sign}{whole} {remainder}/{denominator}"

        self._set_input(f"{decimal_text} = {fraction_text}")
        self.showing_fraction = True
        self.just_calculated = True
        if not self._is_last_entry(decimal_text, fraction_text):
            self._save_calculation(decimal_text, fraction_text, BRANCH_BASIC)

    def _is_last_entry(self, calculation, result):
        if self.connection is None:
            return bool(self.pending_entries) and self.pending_entries[-1][:2] == (
                calculation,
                result,
            )
        cur = self.connection.cursor()
        cur.execute("SELECT calculation, result FROM CALCULATIONS ORDER BY id DESC LIMIT 1;")
        return cur.fetchone() == (calculation, result)

    def _run_in_background(self, work, on_finished, button):
        if button is not None:
            button.setEnabled(False)
        self.status_bar.showMessage("Daten werden geladen …")
        task = BackgroundTask(work, on_finished, button)
        task.signals.finished.connect(self._background_finished)
        task.signals.failed.connect(self._background_failed)
        self.background_tasks.add(task)
        QtCore.QThreadPool.globalInstance().start(task)

    def _close_background_task(self, task):
        self.background_tasks.discard(task)
        if task.button is not None and not sip.isdeleted(task.button):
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

    def _ensure_branches(self):
        cur = self.connection.cursor()
        cur.executemany("INSERT OR IGNORE INTO REF_BRANCHES (id, branch) VALUES (?, ?);", BRANCHES)
        self.connection.commit()

    def _build_file_menu(self) -> None:
        """Datei: Neue Berechnung (aus den geladenen Modulen), Ergebnisliste löschen, Beenden."""
        self.module_menus: dict[str, QtWidgets.QMenu] = {}
        for key, module in self.modules.items():
            menu = self.menu_file_new.addMenu(module.title)
            menu.setObjectName(f"menu_new_{key}")
            self.module_menus[key] = menu
            self._fill_function_menu(key)
        self.menu_file_new.setEnabled(bool(self.modules))
        self.menu_file.addSeparator()
        self.act_clear_history = QAction("Ergebnisliste löschen …", self)
        self.act_clear_history.triggered.connect(self._clear_history)
        self.menu_file.addAction(self.act_clear_history)
        self.menu_file.addSeparator()
        self.act_quit = QAction("Beenden", self)
        self.act_quit.triggered.connect(self.close)
        self.menu_file.addAction(self.act_quit)

    def _fill_function_menu(self, key: str) -> None:
        menu = self.module_menus[key]
        menu.clear()
        for function in self.module_pages[key].functions():
            action = menu.addAction(function.title)
            action.setStatusTip(function.description)
            action.triggered.connect(self._menu_function(key, function))

    def _menu_function(self, key: str, function: BranchFunction) -> Callable[[], None]:
        def start() -> None:
            self.start_function(key, function)

        return start

    def _clear_history(self):
        if self.connection is None:
            return
        if not confirm(
            self,
            "Ergebnisliste löschen",
            "Soll die gesamte Ergebnisliste gelöscht werden?",
            "Löschen",
        ):
            return
        cur = self.connection.cursor()
        cur.execute("DELETE FROM CALCULATIONS;")
        self.connection.commit()
        self.refresh_list()

    def _save_calculation(
        self, expression: str, value: str, branch_id: int, items: Sequence[ResultItem] = ()
    ):
        """
        Eintrag in der Ergebnisliste; ``items`` landen als JSON in der Spalte ITEMS.

        Ist die Ergebnisliste noch gesperrt, wird der Eintrag mit seiner Uhrzeit
        vorgemerkt und beim Entsperren gespeichert.
        """
        stored = items_to_json(items) if items else None
        if self.connection is None:
            created = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
            self.pending_entries.append((expression, value, branch_id, stored, created))
            self._update_calculation_count()
            return
        try:
            cur = self.connection.cursor()
            cur.execute(
                "INSERT INTO CALCULATIONS (calculation, result, branch_id, items) "
                "VALUES (?, ?, ?, ?);",
                (expression, value, branch_id, stored),
            )
            self.connection.commit()
        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self, "Fehler", f"Speichern in der Datenbank fehlgeschlagen:\n{e}"
            )
            return

        self._add_history_entry(expression, value, branch_id, tuple(items))

    def _insert(self, text: str, is_operator: bool = False):
        """
        Hängt Text an die Eingabe an.
        Nach einer Berechnung beginnt eine neue Rechnung:
        - Operator (+ − × ÷): mit Ans starten, z. B. "Ans+5"
        - Zahl/Klammer: alles löschen und neu beginnen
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
        if self.connection is None:
            self.history_model.clear()
            self._update_calculation_count()
            return
        cur = self.connection.cursor()

        cur.execute(
            "SELECT c.calculation, substr(c.result, 1, ?), "
            "datetime(c.created_on, 'localtime'), b.branch, c.items "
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
            for calculation, result, created_on, branch, items in entries:
                header.appendRow(
                    self._history_entry(
                        calculation, result, created_on, branch, items_from_json(items)
                    )
                )
            self.history_model.appendRow(header)
            if self.day_states.get(day, position == 0):
                self.tv_calc_history.expand(header.index())

        self._update_calculation_count()

    def _update_calculation_count(self):
        if self.connection is None:
            waiting = len(self.pending_entries)
            text = "Ergebnisliste gesperrt"
            if waiting:
                text += f" · {waiting} neue Berechnung{'' if waiting == 1 else 'en'} vorgemerkt"
            self.status_calc_count.setText(text)
            return
        self.status_calc_count.setText(
            "gespeicherte Berechnungen: " + str(self.get_calculation_count())
        )

    def _add_history_entry(self, calculation, result, branch_id, items=()):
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
            calculation,
            result,
            now.strftime("%Y-%m-%d %H:%M:%S"),
            BRANCH_NAMES[branch_id],
            items,
        )
        header.insertRow(0, entry)
        header.setData(header.data(COUNT_ROLE) + 1, COUNT_ROLE)
        self._update_calculation_count()

    @staticmethod
    def _history_entry(calculation, result, created_on, branch, items=()):
        shortened = result
        if len(result) > MAX_DISPLAY_LENGTH:
            shortened = result[:MAX_DISPLAY_LENGTH] + " …"

        entry = QStandardItem(calculation)
        entry.setData(shortened, RESULT_ROLE)
        entry.setData(created_on[11:16], TIME_ROLE)
        entry.setData(branch, BRANCH_ROLE)
        entry.setData(tuple(items), ITEMS_ROLE)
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
        """
        Eintrag der Ergebnisliste übernehmen.

        Während einer Parametereingabe kommt ein Wert des Eintrags ins Eingabefeld
        (geprüft wird mit „Weiter“). Sonst lädt ein Grundrechner-Eintrag (auch eine
        Nebenrechnung) seinen Ausdruck, alle anderen geben einen Wert ins Rechenfeld.
        Hat ein Eintrag mehrere Werte, fragt ein Menü, welcher gemeint ist.
        """
        if self.input_panel.is_active():
            self._offer_history_value(index)
            return
        calculation = index.data().removeprefix(NR_PREFIX)
        is_basic = index.data(BRANCH_ROLE) == BRANCH_NAMES[BRANCH_BASIC]
        if is_basic and self._is_calculation(calculation):
            self.show_keypad()
            self._set_input(calculation)
            self.just_calculated = False
            self.showing_fraction = False
            return
        item = self._history_value(index)
        if item is not None and item.value is not None:
            self.show_keypad()
            self._insert_value(item.value)

    def _insert_value(self, value: NumberLike) -> None:
        """
        Wert ins Rechenfeld: ersetzt eine gerade getippte Zahl, sonst wird er angehängt.

        Negative Werte stehen in Klammern, damit sie nach einem Operator eindeutig sind.
        """
        text = format_plain(value)
        if value < 0:
            text = f"({text})"
        self.showing_fraction = False
        if self.just_calculated:
            self.just_calculated = False
            self._set_input(text)
            return
        match = TRAILING_NUMBER.search(self.input_text)
        start = len(self.input_text) if match is None else match.start()
        self._set_input(self.input_text[:start] + text)

    def _offer_history_value(self, index) -> None:
        panel = self.input_panel
        if not panel.accepts_numbers():
            panel.show_choice_hint()
            return
        item = self._history_value(index)
        if item is not None and item.value is not None:
            panel.offer_value(item.value)

    def _history_value(self, index) -> ResultItem | None:
        """
        Der Wert, den ein Eintrag zum Übernehmen anbietet, oder None.

        Einträge ohne gespeicherte Einzelwerte (ältere Datenbanken, Grundrechner)
        bieten ihr Ergebnis an, wenn es eine reine Zahl ist.
        """
        items = [item for item in index.data(ITEMS_ROLE) or () if item.value is not None]
        if not items:
            value = self._plain_result(index.data(RESULT_ROLE))
            if value is None:
                self.status_bar.showMessage(NO_VALUE_MESSAGE, STATUS_MESSAGE_TIME)
                return None
            return ResultItem("Ergebnis", index.data(RESULT_ROLE), value)
        if len(items) == 1:
            return items[0]
        rect = self.tv_calc_history.visualRect(index)
        position = self.tv_calc_history.viewport().mapToGlobal(rect.bottomLeft())
        return self.choose_item(items, position)

    def choose_item(
        self, items: Sequence[ResultItem], position: QtCore.QPoint
    ) -> ResultItem | None:
        """Menü mit den Einzelwerten eines Eintrags; None, wenn nichts gewählt wurde."""
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("menu_take_value")
        menu.setToolTipsVisible(True)
        title = menu.addAction("Welcher Wert soll übernommen werden?")
        title.setEnabled(False)
        menu.addSeparator()
        for position_in_list, item in enumerate(items):
            shown = item.text or format_number(item.value or 0)
            action = menu.addAction(f"{item.label}: {shown}")
            action.setData(position_in_list)
        try:
            chosen = menu.exec(position)
            picked = None if chosen is None else chosen.data()
        finally:
            menu.deleteLater()
        return items[picked] if isinstance(picked, int) else None

    @staticmethod
    def _plain_result(text: str | None) -> Decimal | None:
        """Zahlenwert eines Ergebnistexts, der nur aus einer Zahl oder einem Bruch besteht."""
        cleaned = (text or "").strip()
        if PLAIN_RESULT.fullmatch(cleaned):
            return Decimal(cleaned.replace("−", "-").replace(",", "."))
        match = FRACTION_TEXT.fullmatch(cleaned)
        if match is None:
            return None
        sign, whole, numerator, denominator = match.groups()
        if int(denominator) == 0:
            return None
        value = int(whole or 0) + fraction_to_decimal(int(numerator), int(denominator))
        return -value if sign else value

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

    def _build_view_menu(self) -> None:
        """Ansicht: Hell/Dunkel als Voreinstellung und der Darstellungsdialog (/F60/)."""
        for switch in (self.btn_view_theme, self.act_view_light):
            switch.toggled.connect(
                lambda on: self.apply_theme(theme.LIGHT if on else theme.DARK)
            )
        self.menu_view.addSeparator()
        self.act_appearance = QAction("Darstellung …", self)
        self.act_appearance.setStatusTip("Schriftart, Schriftgröße und Hintergrundfarbe wählen")
        self.act_appearance.triggered.connect(self.open_appearance)
        self.menu_view.addAction(self.act_appearance)

    def _stored_theme(self):
        return theme.LIGHT if self.settings.value(SETTING_THEME) == theme.LIGHT else theme.DARK

    def _stored_appearance(self) -> Appearance:
        """Gespeicherte Darstellung (/W30/), sonst Systemschrift, 10 pt und Theme-Hintergrund."""
        family = self.settings.value(SETTING_FONT_FAMILY)
        try:
            size = int(self.settings.value(SETTING_FONT_SIZE, theme.BASE_FONT_SIZE))
        except (TypeError, ValueError):
            size = theme.BASE_FONT_SIZE
        stored = Appearance(
            family if isinstance(family, str) else "",
            size,
            str(self.settings.value(SETTING_BACKGROUND, "")),
        )
        return self._checked_appearance(stored)

    def _checked_appearance(self, appearance: Appearance) -> Appearance:
        family = appearance.family.strip() or QtWidgets.QApplication.font().family()
        try:
            background = normalize_color(appearance.background)
        except ValueError:
            background = theme.BACKGROUNDS[self.theme_name]
        return Appearance(family, clamp_font_size(appearance.size), background)

    def default_appearance(self) -> Appearance:
        """Standarddarstellung für „Zurücksetzen“: Systemschrift, 10 pt, Hintergrund des Themes."""
        family = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
        return Appearance(family, theme.BASE_FONT_SIZE, theme.BACKGROUNDS[self.theme_name])

    def open_appearance(self) -> None:
        """
        Darstellungsdialog: Änderungen zeigt nur seine Vorschau.

        Erst „Übernehmen“ wendet sie auf alle offenen Fenster an (/T90/) und
        speichert sie; „Abbrechen“ lässt das Programm unverändert.
        """
        dialog = AppearanceDialog(self.appearance, self.default_appearance(), self)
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
        self.settings.setValue(SETTING_FONT_FAMILY, self.appearance.family)
        self.settings.setValue(SETTING_FONT_SIZE, self.appearance.size)
        self.settings.setValue(SETTING_BACKGROUND, self.appearance.background)

    def apply_theme(self, name):
        """Hell/Dunkel als Voreinstellung: setzt auch die Hintergrundfarbe des Themes."""
        self.theme_name = theme.LIGHT if name == theme.LIGHT else theme.DARK
        self.appearance = replace(self.appearance, background=theme.BACKGROUNDS[self.theme_name])
        self.settings.setValue(SETTING_THEME, self.theme_name)
        self._save_appearance()
        self._refresh_style()

    def _refresh_style(self):
        is_light = self.theme_name == theme.LIGHT
        app = QtWidgets.QApplication.instance()
        palette = make_palette(PALETTE_LIGHT if is_light else PALETTE_DARK)
        background = self.appearance.background
        palette.setColor(QPalette.ColorRole.Window, QColor(background))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(text_color_for(background)))
        app.setPalette(palette)
        font = QFont(self.appearance.family)
        font.setPointSize(self.appearance.size)
        app.setFont(font)
        self.setProperty("theme", self.theme_name)
        self.setStyleSheet(theme.stylesheet(self.appearance))
        for switch in (self.btn_view_theme, self.act_view_light):
            switch.blockSignals(True)
            switch.setChecked(is_light)
            switch.blockSignals(False)
        self.key_size = None
        self._fit_calculator()

    @override
    def keyPressEvent(self, event):
        """Tasten ohne Ziel landen während einer Parametereingabe im Eingabemodul."""
        if self.input_panel.is_active() and self.input_panel.handle_key(event):
            return
        super().keyPressEvent(event)

    @override
    def closeEvent(self, event):
        self._save_splitter()
        self._close_db()
        event.accept()

    def _close_db(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def get_calculation_count(self) -> int:
        """Gespeicherte Einträge; gesperrt die Zahl der vorgemerkten Berechnungen."""
        if self.connection is None:
            return len(self.pending_entries)
        cur = self.connection.cursor()
        cur.execute("SELECT COUNT(*) FROM CALCULATIONS;")
        return cur.fetchone()[0]
