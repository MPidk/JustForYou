"""Zeichnen der Ergebnisliste: Tagesüberschriften und Einträge (``HistoryDelegate``)."""

from typing import override

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPolygon

from mainwindow.painting import (
    ALIGN_LEFT,
    ALIGN_RIGHT,
    MUTED_SHARE,
    blend,
    draw_stacked_fraction,
    stacked_fraction_width,
)
from mainwindow.shared import (
    BRANCH_ROLE,
    COUNT_ROLE,
    FRACTION_IN_INPUT,
    FRACTION_TEXT,
    RESULT_ROLE,
    TIME_ROLE,
)

ROW_PADDING = 8
LINE_GAP = 3
TAG_PADDING = 6
RESULT_FONT_SCALE = 1.15
TAG_FONT_SCALE = 0.85



class HistoryDelegate(QtWidgets.QStyledItemDelegate):
    """
    Zeichnet die Ergebnisliste.

    Tage erscheinen als aufklappbare Überschriften mit Anzahl, Einträge mit
    Uhrzeit, Bereich (z. B. „Prozentrechner“) und Ergebnis; Brüche gestapelt.
    """

    @staticmethod
    def _result_font(font: QFont) -> QFont:
        """Fette, größere Schrift für das Ergebnis."""
        result_font = QFont(font)
        result_font.setBold(True)
        result_font.setPointSizeF(font.pointSizeF() * RESULT_FONT_SCALE)
        return result_font

    @override
    def sizeHint(
        self, option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex
    ) -> QtCore.QSize:
        """Zeilenhöhe für Tagesüberschrift oder Eintrag mit Ergebnis."""
        line_height = option.fontMetrics.height()
        if not index.parent().isValid():
            return QtCore.QSize(0, line_height + 2 * ROW_PADDING)

        line_height = self._top_height(option.fontMetrics, index.data())

        result_height = QFontMetrics(self._result_font(option.font)).height()
        if FRACTION_TEXT.fullmatch(index.data(RESULT_ROLE)):
            result_height = 2 * result_height + 4
        return QtCore.QSize(0, line_height + LINE_GAP + result_height + 2 * ROW_PADDING)

    @override
    def paint(
        self, painter: QPainter, option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex
    ) -> None:
        """Zeile als Tagesüberschrift oder als Eintrag zeichnen."""
        painter.save()
        text_color = option.palette.color(QPalette.ColorRole.Text)
        base_color = option.palette.color(QPalette.ColorRole.Base)
        if index.parent().isValid():
            self._paint_entry(painter, option, index, text_color, base_color)
        else:
            self._paint_day(painter, option, index, text_color, base_color)
        painter.restore()

    @staticmethod
    def _paint_day(
        painter: QPainter,
        option: QtWidgets.QStyleOptionViewItem,
        index: QtCore.QModelIndex,
        text_color: QColor,
        base_color: QColor,
    ) -> None:
        """Tagesüberschrift mit Pfeil, Datum und Anzahl der Einträge zeichnen."""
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

    def _paint_entry(
        self,
        painter: QPainter,
        option: QtWidgets.QStyleOptionViewItem,
        index: QtCore.QModelIndex,
        text_color: QColor,
        base_color: QColor,
    ) -> None:
        """Eintrag mit Rechnung, Uhrzeit, Modulkennung und Ergebnis zeichnen."""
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
    def _paint_tag(
        painter: QPainter,
        rect: QtCore.QRect,
        text: str,
        font: QFont,
        text_color: QColor,
        base_color: QColor,
    ) -> int:
        """Kennung als abgerundetes Etikett zeichnen; gibt dessen Breite zurück."""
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

    def _paint_result(
        self, painter: QPainter, rect: QtCore.QRect, result: str, font: QFont, color: QColor
    ) -> None:
        """Ergebnis rechtsbündig zeichnen, Brüche gestapelt, sonst ggf. gekürzt."""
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
    def _draw_fraction(painter: QPainter, rect: QtCore.QRect, parts: tuple[str, ...]) -> None:
        """Gemischten Bruch mit Vorzeichen und ganzer Zahl rechtsbündig zeichnen."""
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
    def _top_height(metrics: QFontMetrics, calculation: str) -> int:
        """Höhe der Rechnungszeile, mit Bruch doppelt so hoch."""
        if FRACTION_IN_INPUT.search(calculation):
            return 2 * metrics.height() + 3
        return metrics.height()

    @staticmethod
    def _draw_expression(
        painter: QPainter, metrics: QFontMetrics, area: QtCore.QRect, available: int, text: str
    ) -> None:
        """Rechnung linksbündig zeichnen, Brüche gestapelt, rechts abgeschnitten."""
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

