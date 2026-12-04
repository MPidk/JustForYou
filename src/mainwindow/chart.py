"""
Verlaufsdiagramm für Zeitreihen aus Branchenfunktionen (``FunctionResult.series``).

Das Hauptfenster legt für jedes Modul, das eine Funktion mit ``shows_series``
hat, ein Diagramm unter der Funktionsliste an. Die Rechenlogik bleibt Qt-frei,
hier wird nur gezeichnet.
"""

from datetime import date
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen, QPolygonF

from grundrechner.mod_calcbase import Series, format_cents, format_number
from mainwindow.painting import ALIGN_LEFT, ALIGN_RIGHT, MUTED_SHARE, blend

CHART_LINE_LIGHT = QColor("#2A78D6")
CHART_LINE_DARK = QColor("#3987E5")
CHART_PADDING = 12
CHART_TICK_COUNT = 4
CHART_MIN_HEIGHT = 160
MONTHS = ("Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")
EMPTY_TEXT = "Noch kein Verlauf."


class SeriesChart(QtWidgets.QWidget):
    """
    Liniendiagramm einer Zeitreihe mit Achsen, Endwert und Wert unter dem Mauszeiger.

    ``empty_text`` steht im Diagramm, solange noch keine Zeitreihe gesetzt ist.
    """

    def __init__(self, empty_text: str = EMPTY_TEXT, parent: QtWidgets.QWidget | None = None):
        """Leeres Liniendiagramm mit Platzhaltertext anlegen."""
        super().__init__(parent)
        self.setObjectName("wdg_series_chart")
        self.setMinimumHeight(CHART_MIN_HEIGHT)
        self.empty_text = empty_text
        self.title = ""
        self.unit = ""
        self.history: list[tuple[date, float]] = []
        self.hover_index: int | None = None
        self.setMouseTracking(True)

    def set_series(self, series: Series) -> None:
        """Zeitreihe übernehmen und neu zeichnen."""
        self.title = series.title
        self.unit = series.unit
        self.history = [(day, float(value)) for day, value in series.points]
        self.hover_index = None
        values = [value for _day, value in self.history]
        self.setAccessibleDescription(
            f"{self.title}: zuletzt {self.value_text(values[-1])}, "
            f"Minimum {self.value_text(min(values))}, Maximum {self.value_text(max(values))}"
        )
        self.update()

    def clear(self) -> None:
        """Keine Zeitreihe; das Diagramm zeigt wieder ``empty_text``."""
        self.title = ""
        self.unit = ""
        self.history = []
        self.hover_index = None
        self.setAccessibleDescription("")
        self.update()

    def value_text(self, value: float) -> str:
        """Wert mit zwei Nachkommastellen und Einheit, z. B. „210,75 €“."""
        return f"{format_cents(value)} {self.unit}".rstrip()

    def ticks(self) -> list[float]:
        """Schritt 1/2/2,5/5/10·10^n aus Spanne/Tickzahl, Ticks bis über das Maximum."""
        values = [value for _day, value in self.history]
        low, high = min(values), max(values)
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

    def _plot_rect(self, ticks: list[float]) -> QtCore.QRect:
        """Zeichenfläche ohne Ränder für Achsenbeschriftung und Titel."""
        metrics = self.fontMetrics()
        widest_tick = max(metrics.horizontalAdvance(format_number(tick)) for tick in ticks)
        left = CHART_PADDING + widest_tick + 8
        end_label = metrics.horizontalAdvance(self.value_text(self.history[-1][1]))
        right = end_label + 18 + CHART_PADDING
        top = metrics.height() + 2 * CHART_PADDING + 6
        bottom = metrics.height() + CHART_PADDING + 8
        return QtCore.QRect(left, top, self.width() - left - right, self.height() - top - bottom)

    def _point(self, plot: QtCore.QRect, ticks: list[float], index: int) -> QtCore.QPointF:
        """Bildschirmpunkt eines Werts im Diagramm."""
        value = self.history[index][1]
        x = plot.left() + plot.width() * index / (len(self.history) - 1)
        y = plot.bottom() - plot.height() * (value - ticks[0]) / (ticks[-1] - ticks[0])
        return QtCore.QPointF(x, y)

    @override
    def mouseMoveEvent(self, event: QtGui.QMouseEvent | None) -> None:
        """Nächsten Datenpunkt unter der Maus hervorheben."""
        if event is None or not self.history:
            return
        plot = self._plot_rect(self.ticks())
        ratio = (event.position().x() - plot.left()) / max(plot.width(), 1)
        index = round(max(0.0, min(1.0, ratio)) * (len(self.history) - 1))
        if index != self.hover_index:
            self.hover_index = index
            self.update()

    @override
    def leaveEvent(self, _event: QtCore.QEvent | None) -> None:
        """Hervorhebung entfernen, wenn die Maus das Diagramm verlässt."""
        self.hover_index = None
        self.update()

    @override
    def paintEvent(self, _event: QtGui.QPaintEvent | None) -> None:
        """Diagramm mit Rahmen, Titel, Achsen, Linie und Hervorhebung zeichnen."""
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
                self.empty_text,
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
            colors = (line, base, text, muted)
            self._draw_hover(painter, plot, points[self.hover_index], self.hover_index, colors)

    def _draw_title(self, painter: QPainter, color: QColor) -> None:
        """Titel fett und bei Bedarf gekürzt zeichnen."""
        title_font = QFont(self.font())
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(color)
        width = self.width() - 2 * CHART_PADDING
        area = QtCore.QRect(CHART_PADDING, CHART_PADDING, width, self.fontMetrics().height())
        elided = QFontMetrics(title_font).elidedText(
            self.title, QtCore.Qt.TextElideMode.ElideRight, width
        )
        painter.drawText(area, ALIGN_LEFT, elided)
        painter.setFont(self.font())

    def _draw_axes(
        self, painter: QPainter, plot: QtCore.QRect, ticks: list[float], muted: QColor, grid: QColor
    ) -> None:
        """Je Tick Gitterlinie und Wert (ohne Überlappung), Monatsnamen beim Monatswechsel."""
        metrics = self.fontMetrics()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        last_label: int | None = None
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
        for index, (day, _value) in enumerate(self.history):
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

    def _draw_line(
        self,
        painter: QPainter,
        points: list[QtCore.QPointF],
        line: QColor,
        base: QColor,
        text: QColor,
    ) -> None:
        """Kurslinie mit Endpunkt und Beschriftung des letzten Werts zeichnen."""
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
            self.value_text(self.history[-1][1]),
        )

    @staticmethod
    def _draw_marker(painter: QPainter, point: QtCore.QPointF, line: QColor, base: QColor) -> None:
        """Runden Punkt mit Rand an der Stelle zeichnen."""
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawEllipse(point, 6, 6)
        painter.setBrush(line)
        painter.drawEllipse(point, 4, 4)

    def _draw_hover(
        self,
        painter: QPainter,
        plot: QtCore.QRect,
        point: QtCore.QPointF,
        index: int,
        colors: tuple[QColor, QColor, QColor, QColor],
    ) -> None:
        """Senkrechte Linie, Punkt und Infokasten zum Datenpunkt unter der Maus zeichnen."""
        line, base, text, muted = colors
        painter.setPen(muted)
        painter.drawLine(
            QtCore.QPointF(point.x(), plot.top()), QtCore.QPointF(point.x(), plot.bottom())
        )
        self._draw_marker(painter, point, line, base)

        day, value = self.history[index]
        value_text = self.value_text(value)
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
