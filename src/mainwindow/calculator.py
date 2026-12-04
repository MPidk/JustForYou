"""Grundrechner: Eingabe, Anzeige mit Siebensegment-Schrift, Brüche, Tastengröße."""

import re
from decimal import Decimal

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QImage,
    QKeySequence,
    QPainter,
    QPalette,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextImageFormat,
)

from grundrechner.mod_basiccalc import BasicCalculator
from grundrechner.mod_calcbase import (
    CalculatorError,
    NumberLike,
    format_number,
    format_plain,
)
from grundrechner.mod_fractions import fraction_parts, fraction_to_decimal, mixed_parts
from mainwindow import theme
from mainwindow.base import MainwindowBase
from mainwindow.painting import (
    MUTED_SHARE,
    blend,
    draw_stacked_fraction,
    stacked_fraction_width,
)
from mainwindow.shared import (
    BASIC_BRANCH,
    CALC_COLUMN,
    FRACTION_IN_INPUT,
    RESULT_PREFIX,
    SPLITTER_STRETCH,
)

MODULES_MIN_WIDTH = 430

SIGN_CONTEXT = "(+−-×*÷/ "

TRAILING_NUMBER = re.compile(r"(?:[0-9]+/[0-9]+|[0-9]+(?:,[0-9]*)?|Ans)$")

KEY_MIN = 52

KEY_MAX = 96

KEY_GAP_SHARE = 0.19

SEGMENT_FAMILY = "DSEG7 Classic"

SEGMENT_CHARS = "0123456789,."

SEGMENT_TEXT = re.compile(r"[0-9,.]+|[^0-9,.]+")

DISPLAY_MIN_FONT = 28

DISPLAY_MAX_FONT = 80

DISPLAY_KEY_SHARE = 0.75

EXPRESSION_SHARE = 0.42

EXPRESSION_MIN_FONT = 14

FRACTION_PART_SHARE = 0.58

DISPLAY_SLACK = 4

DISPLAY_KEY_RESERVE = 1.25


class CalculatorMixin(MainwindowBase):
    """Grundrechner: Eingabe, Anzeige mit Siebensegment-Schrift, Brüche, Tastengröße."""

    def _setup_display(self) -> None:
        """Anzeige rechtsbündig einrichten und Zeitgeber zum Einpassen anlegen."""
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

    def _calculator_space(self) -> tuple[float, float, int]:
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

    def _key_size(self, width: float, height: float) -> int:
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

    def _fit_calculator(self) -> None:
        """
        Tastengröße aus Platz, Min/Max-Breite des Gehäuses, Abstände, Display-Höhe und QSS setzen.

        Breiter als für die größten Tasten, die die Höhe erlaubt, wird das Gehäuse
        nicht; schmaler ziehen lässt es sich bis zur kleinsten Tastengröße. Beides
        mindestens so breit, wie das Eingabemodul ohne Abschneiden braucht (wichtig
        bei großer Schrift); ebenso bleibt die Modulspalte so breit wie ihr Inhalt.
        Die Tastengröße lässt Platz für Rand und Scrollleiste des Eingabemoduls, damit
        dessen Tasten genauso groß werden wie die des Grundrechners.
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
        overhead = self.input_panel.keypad_overhead()
        body = self.frm_calc_body
        maximum = max(self._keypad_extent(columns, widest) + overhead, panel) + chrome_width
        minimum = max(self._keypad_extent(columns, KEY_MIN) + overhead, panel) + chrome_width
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
        key = self._key_size(width - overhead, height)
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
            self.input_panel.set_key_size(key, gap)
            self.frm_calc_body.setStyleSheet(theme.keypad_stylesheet(key))
        self._render_display()

    def _setup_keyboard(self) -> None:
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

    def _toggled_fraction(self, text: str) -> str | None:
        """Letzte Zahl per Regex: a/b wird Dezimalzahl, Zahl/Ans per fraction_parts ein Bruch."""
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

        value = self.last_result if token == "Ans" else Decimal(token.replace(",", "."))
        if value is None:
            return None
        negative, top, bottom = fraction_parts(value)
        return f"{before}{'−' if negative else ''}{top}/{bottom}"

    @staticmethod
    def _toggled_sign(text: str) -> str:
        """Vorzeichen der letzten Zahl im Text umschalten."""
        if text[-1:] == ")":
            return text
        match = TRAILING_NUMBER.search(text)
        start = match.start() if match else len(text)
        before = text[:start]
        if before.endswith(("−", "-")) and (len(before) == 1 or before[-2] in SIGN_CONTEXT):
            return before[:-1] + text[start:]
        return before + "−" + text[start:]

    def _set_input(self, text: str) -> None:
        """Eingabetext setzen und die Anzeige neu zeichnen."""
        self.input_text = text
        self._render_display()

    def _display_lines(self) -> list[str]:
        """Zeilen der Anzeige, die Ergebniszeile ohne Präfix."""
        lines = self.input_text.split("\n")
        if len(lines) > 1:
            lines[-1] = lines[-1].removeprefix(RESULT_PREFIX)
        return lines

    def _render_display(self) -> None:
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

    def _fill_display(
        self, lines: list[str], big: int, small: int, color: QColor, muted: QColor
    ) -> None:
        """Anzeige zeilenweise füllen: letzte Zeile groß, frühere klein und gedämpft."""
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

    def _display_sizes(self, lines: list[str]) -> tuple[int, int]:
        """Schriftgrößen so wählen, dass alle Zeilen in die Anzeige passen."""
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
    def _display_font(text: str, size: int) -> QFont:
        """Siebensegment-Schrift für Ziffern, sonst die normale Schrift."""
        family = SEGMENT_FAMILY
        if text[0] not in SEGMENT_CHARS:
            family = QtWidgets.QApplication.font().family()
        font = QFont(family)
        font.setPixelSize(max(1, size))
        return font

    def _fraction_font(self, size: int) -> QFont:
        """Kleinere Schrift für Zähler und Nenner."""
        return self._display_font("0", round(size * FRACTION_PART_SHARE))

    def _line_height(self, line: str, size: int) -> int:
        """Höhe einer Anzeigezeile, mit Brüchen entsprechend höher."""
        height = QFontMetrics(self._display_font("0", size)).height()
        if FRACTION_IN_INPUT.search(line):
            part = QFontMetrics(self._fraction_font(size)).height()
            height = max(height, 2 * part + 4)
        return height

    def _line_width(self, line: str, size: int) -> float:
        """Breite einer Anzeigezeile samt gestapelter Brüche."""
        width = 0.0
        parts = FRACTION_IN_INPUT.split(line)
        for index in range(0, len(parts), 3):
            for run in SEGMENT_TEXT.findall(parts[index]):
                width += QFontMetricsF(self._display_font(run, size)).horizontalAdvance(run)
            if index + 2 < len(parts):
                metrics = QFontMetrics(self._fraction_font(size))
                width += stacked_fraction_width(metrics, parts[index + 1], parts[index + 2]) + 1
        return width

    def _insert_line(self, cursor: QTextCursor, line: str, size: int, color: QColor) -> None:
        """Zeile in die Anzeige schreiben, Brüche als Bilder einfügen."""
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

    def _align_display_bottom(self) -> None:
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

    def _fraction_image(
        self, numerator: str, denominator: str, font: QFont, color: QColor
    ) -> QTextImageFormat:
        """Gestapelten Bruch als Bild für die Anzeige zeichnen."""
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

    @staticmethod
    def _calculate_expression(expression: str) -> Decimal:
        """Grundrechner: nur Grundrechenarten, Klammern und Brüche (/F170/–/F195/)."""
        return BasicCalculator().calculate(expression)

    def _toggle_result_fraction(self) -> None:
        """Per showing_fraction wechseln; mixed_parts gibt Ganzes, Rest, Nenner."""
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
            self._save_calculation(decimal_text, fraction_text, BASIC_BRANCH)

    def _insert(self, text: str, is_operator: bool = False) -> None:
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

    def _is_calculation(self, calculation: str) -> bool:
        """True, wenn der Text ein gültiger Rechenausdruck ist."""
        try:
            self._calculate_expression(calculation.replace("(-)", "-"))
        except CalculatorError:
            return False
        return True
