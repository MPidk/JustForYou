"""Gemeinsame Bausteine für das Eingabefeld und die Dialoge des Eingabemoduls."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

KEY_MIN_WIDTH = 64
KEY_MIN_HEIGHT = 52
BUTTON_MIN_HEIGHT = 44
FIELD_MIN_HEIGHT = 48
GRID_SPACING = 8
SOFT_HYPHEN = "­"
MIN_PIECE = "MM-"
DIALOG_STYLE = (
    'QLineEdit[state="error"] { border: 2px solid #FF453A; }\n'
    'QPushButton[key="true"] { padding: 0px 4px; }\n'
    "QPushButton:disabled { color: rgba(128, 128, 128, 170); background: transparent;"
    " border: 2px dashed rgba(128, 128, 128, 130); }"
)
REFIT_EVENTS = (
    QtCore.QEvent.Type.FontChange,
    QtCore.QEvent.Type.StyleChange,
    QtCore.QEvent.Type.ShowToParent,
    QtCore.QEvent.Type.HideToParent,
)


def set_state(widget: QtWidgets.QWidget, state: str) -> None:
    """Setzt die Stylesheet-Eigenschaft ``state`` und zeichnet das Widget neu."""
    widget.setProperty("state", state)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def confirm(parent: QtWidgets.QWidget | None, title: str, text: str, accept_text: str) -> bool:
    """
    Rückfrage mit deutsch beschrifteten Schaltflächen: ``accept_text`` oder „Abbrechen“.

    Die Standardknöpfe von Qt („Yes“/„No“) wären ohne Übersetzungsdatei englisch.
    """
    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, title, text, parent=parent)
    accept = box.addButton(accept_text, QtWidgets.QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("Abbrechen", QtWidgets.QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is accept


def make_label(name: str, text: str = "", role: str = "") -> QtWidgets.QLabel:
    """Beschriftung mit Objektname und Stilrolle (z. B. „heading“, „hint“)."""
    label = QtWidgets.QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    if role:
        label.setProperty("role", role)
    return label


class KeyButton(QtWidgets.QPushButton):
    """
    Taste, die nie kleiner wird, als ihr Text bei der aktuellen Schrift braucht.

    Die Mindestgröße folgt aus Schrift, Rahmen und Innenabstand des Stils, damit
    auch bei 32 pt kein Tastentext abgeschnitten wird; kleiner als
    ``minimum_width`` × ``minimum_height`` wird sie nie.
    """

    minimum_width = KEY_MIN_WIDTH
    minimum_height = KEY_MIN_HEIGHT
    radius = -1

    @override
    def sizeHint(self) -> QtCore.QSize:
        """Bevorzugte Größe, mindestens die Mindestgröße der Taste."""
        floor = QtCore.QSize(self.minimum_width, self.minimum_height)
        return super().sizeHint().expandedTo(floor)

    @override
    def minimumSizeHint(self) -> QtCore.QSize:
        """Mindestgröße gleich der bevorzugten Größe."""
        return self.sizeHint()

    @override
    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """Eckenradius nach einer Größenänderung anpassen."""
        super().resizeEvent(event)
        self.fit_radius()

    def fit_radius(self) -> None:
        """
        Ecken so rund wie möglich: Radius gleich der halben kürzeren Seite.

        Ein Radius aus dem Stylesheet, der größer als die halbe Höhe ist (etwa der
        Radius der großen Rechnertasten), lässt Qt die Ecken gar nicht runden.
        """
        radius = min(self.width(), self.height()) // 2
        if radius <= 0 or radius == self.radius:
            return
        self.radius = radius
        self.setStyleSheet(f"border-radius: {radius}px;")


def make_key(
    name: str,
    text: str,
    role: str,
    tooltip: str = "",
    min_height: int = KEY_MIN_HEIGHT,
    min_width: int = KEY_MIN_WIDTH,
) -> KeyButton:
    """
    Taste der Bildschirmtastatur.

    Tasten nehmen keinen Fokus an, damit das Eingabefeld ihn behält und
    die physische Tastatur nach einem Klick weiter dort schreibt.
    """
    button = KeyButton(text)
    button.minimum_height = min_height
    button.minimum_width = min_width
    button.setObjectName(name)
    button.setProperty("role", role)
    button.setProperty("key", True)
    expanding = QtWidgets.QSizePolicy.Policy.Expanding
    button.setSizePolicy(expanding, expanding)
    button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    button.setAutoDefault(False)
    if tooltip:
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
    return button


def size_keypad(
    grid: QtWidgets.QGridLayout, key: int, gap: int, minimum: int = KEY_MIN_HEIGHT
) -> None:
    """
    Tasten eines Tastenfelds quadratisch bis ``key`` Pixel, wie im Grundrechner.

    Damit sehen Grundrechner, Eingabefeld und Nebenrechnung gleich aus. Wie im
    Grundrechner ist ``key`` die Höchstgröße und ``minimum`` die Mindestgröße,
    damit das Feld die Spalte nicht breiter hält, als der Grundrechner sie
    braucht. Eine Taste über mehrere Spalten (z. B. „0“) wird um diese Spalten
    samt Abstand breiter; ``gap`` ist der Abstand zwischen den Tasten.
    """
    grid.setHorizontalSpacing(gap)
    grid.setVerticalSpacing(gap)
    grid.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
    for index in range(grid.count()):
        item = grid.itemAt(index)
        widget = item.widget() if item is not None else None
        if not isinstance(widget, KeyButton):
            continue
        _row, _column, rows, columns = grid.getItemPosition(index)
        widget.setMinimumSize(span(columns, minimum, gap), span(rows, minimum, gap))
        widget.setMaximumSize(span(columns, key, gap), span(rows, key, gap))


def span(count: int, key: int, gap: int) -> int:
    """Ausdehnung von ``count`` Tasten der Größe ``key`` samt Abständen ``gap``."""
    return count * key + (count - 1) * gap


def make_button(name: str, text: str, role: str = "", tooltip: str = "") -> QtWidgets.QPushButton:
    """Schaltfläche unterhalb der Tastatur, ausreichend groß für Touch und Sehschwäche."""
    button = QtWidgets.QPushButton(text)
    button.setObjectName(name)
    if role:
        button.setProperty("role", role)
    button.setMinimumHeight(BUTTON_MIN_HEIGHT)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def is_printable(text: str) -> bool:
    """True, wenn eine Taste sichtbaren Text liefert (keine Steuertaste wie Pfeil oder F1)."""
    return bool(text) and text.isprintable()


def plain(label: str) -> str:
    """Beschriftung ohne weiche Trennstellen, so wie sie in einer Zeile erscheint."""
    return label.replace(SOFT_HYPHEN, "")


def needed_size(button: QtWidgets.QPushButton, text: str) -> QtCore.QSize:
    """Größe, die ``button`` für ``text`` braucht: Schrift, Rahmen und Innenabstand laut Stil."""
    button.ensurePolished()
    option = QtWidgets.QStyleOptionButton()
    button.initStyleOption(option)
    option.text = text
    flags = QtCore.Qt.TextFlag.TextShowMnemonic.value
    content = button.fontMetrics().size(flags, text)
    contents = QtWidgets.QStyle.ContentsType.CT_PushButton
    size = button.style().sizeFromContents(contents, option, content, button)
    return QtCore.QSize(size).expandedTo(QtCore.QSize(1, button.minimumHeight()))


def _pieces(label: str) -> list[tuple[str, str]]:
    """
    Zeichenweise je Wort: an weichem Trennstrich und Bindestrich in (Stück, Verbindung) schneiden.

    Die Verbindung ist ein Leerzeichen, nichts (nach einem Bindestrich) oder eine
    weiche Trennstelle, die am Zeilenende als „-“ erscheint.
    """
    pieces: list[tuple[str, str]] = []
    for word in label.split():
        current = ""
        for char in word:
            if char == SOFT_HYPHEN:
                if current:
                    pieces.append((current, SOFT_HYPHEN))
                    current = ""
            elif char == "-" and current:
                pieces.append((current + "-", ""))
                current = ""
            else:
                current += char
        if current:
            pieces.append((current, " "))
        elif pieces:
            last_piece, _joiner = pieces[-1]
            pieces[-1] = (last_piece, " ")
    return pieces


def _line(pieces: list[tuple[str, str]]) -> str:
    """Wortteile zu einer Zeile verbinden, am Ende ggf. mit Trennstrich."""
    text = ""
    for index, (piece, joiner) in enumerate(pieces):
        text += piece
        last = index == len(pieces) - 1
        if last and joiner == SOFT_HYPHEN:
            text += "-"
        elif not last and joiner == " ":
            text += " "
    return text


def _split_word(word: str, fits: Callable[[str], bool]) -> list[str]:
    """Trennt ein zu langes Wort hart mit „-“ in Stücke, die jeweils passen."""
    lines: list[str] = []
    rest = word
    while len(rest) > 1 and not fits(rest):
        cut = 1
        while cut < len(rest) - 1 and fits(rest[: cut + 1] + "-"):
            cut += 1
        lines.append(rest[:cut] + "-")
        rest = rest[cut:]
    if rest:
        lines.append(rest)
    return lines


def wrap_label(label: str, fits: Callable[[str], bool], split_words: bool = False) -> str | None:
    """
    Greedy: Stücke aus _pieces anhängen, solange fits() gilt; zu lange Wörter trennen oder None.

    Jede Zeile soll ``fits`` erfüllen. Passt ein einzelnes Wort nicht, wird es
    mit ``split_words`` hart getrennt, sonst ist das Ergebnis None.
    """
    lines: list[str] = []
    current: list[tuple[str, str]] = []
    for piece in _pieces(label):
        if current and fits(_line(current + [piece])):
            current.append(piece)
            continue
        if current:
            lines.append(_line(current))
        current = [piece]
        piece_text = _line(current)
        if fits(piece_text):
            continue
        if not split_words:
            return None
        lines.extend(_split_word(piece_text, fits))
        current = []
    if current:
        lines.append(_line(current))
    return "\n".join(lines)


@dataclass(frozen=True)
class GridPlan:
    """Anordnung einer ``ButtonGrid`` für eine bestimmte Breite."""

    columns: int
    texts: tuple[str, ...]
    rows: tuple[int, ...]

    @property
    def height(self) -> int:
        """Gesamthöhe aller Zeilen samt Abständen."""
        return sum(self.rows) + GRID_SPACING * max(0, len(self.rows) - 1)


class ButtonGrid(QtWidgets.QWidget):
    """
    Schaltflächen in höchstens ``max_columns`` Spalten, so niedrig wie möglich.

    Texte brechen bei Bedarf an Leerzeichen, Bindestrichen und weichen
    Trennstellen (``SOFT_HYPHEN``) um, oder die Schaltflächen rücken untereinander;
    gewählt wird die Anordnung mit der geringsten Gesamthöhe, bei Gleichstand die
    ohne Umbruch. So wird kein Text abgeschnitten, auch nicht bei 32 pt. Die Höhe
    hängt von der Breite ab (``heightForWidth``).
    """

    def __init__(
        self, name: str, max_columns: int, parent: QtWidgets.QWidget | None = None
    ) -> None:
        """Tastenraster mit höchstens max_columns Spalten anlegen."""
        super().__init__(parent)
        self.setObjectName(name)
        self.max_columns = max(1, max_columns)
        self._buttons: list[QtWidgets.QPushButton] = []
        self._labels: list[str] = []
        self._plans: dict[int, GridPlan] = {}
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._arrange)
        preferred = QtWidgets.QSizePolicy.Policy.Preferred
        policy = QtWidgets.QSizePolicy(preferred, preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def add_button(
        self, button: QtWidgets.QPushButton, label: str | None = None
    ) -> QtWidgets.QPushButton:
        """
        Nimmt ``button`` auf; ``label`` darf weiche Trennstellen enthalten.

        Ein vorher ausdrücklich versteckter Knopf bleibt versteckt. Alle anderen
        werden gezeigt, auch wenn das Raster schon sichtbar ist (``setParent``
        allein ließe sie dann unsichtbar).
        """
        text = button.text() if label is None else label
        hidden = button.isHidden() and button.testAttribute(
            QtCore.Qt.WidgetAttribute.WA_WState_ExplicitShowHide
        )
        button.setParent(self)
        button.setVisible(not hidden)
        button.setText(plain(text))
        self._buttons.append(button)
        self._labels.append(text)
        button.installEventFilter(self)
        self._changed()
        return button

    def buttons(self) -> list[QtWidgets.QPushButton]:
        """Die Schaltflächen in Einfügereihenfolge."""
        return list(self._buttons)

    def clear(self) -> None:
        """Entfernt alle Schaltflächen (sicher auch aus deren eigenem clicked-Signal heraus)."""
        for button in self._buttons:
            button.removeEventFilter(self)
            button.hide()
            button.setObjectName("")
            button.deleteLater()
        self._buttons = []
        self._labels = []
        self._changed()

    def plan(self, width: int) -> GridPlan:
        """Spalten, Texte und Zeilenhöhen für die Breite ``width``."""
        width = max(1, width)
        if width not in self._plans:
            self._plans[width] = self._make_plan(width)
        return self._plans[width]

    def _visible(self) -> list[tuple[QtWidgets.QPushButton, str]]:
        """Sichtbare Tasten mit ihren Beschriftungen."""
        return [
            (button, label)
            for button, label in zip(self._buttons, self._labels, strict=True)
            if button.isVisibleTo(self)
        ]

    def _make_plan(self, width: int) -> GridPlan:
        """
        Niedrigste Anordnung für die Breite ``width`` suchen.

        Probiert wird jede Spaltenzahl von ``max_columns`` abwärts, erst ohne,
        dann mit Zeilenumbruch in den Tasten. Gewinnt der Plan mit der geringsten
        Höhe; bei Gleichstand bleibt der zuerst gefundene (ohne Umbruch, mehr
        Spalten). Passt nichts, kommt jede Taste in eine eigene Zeile, lange
        Wörter werden hart getrennt.
        """
        entries = self._visible()
        if not entries:
            return GridPlan(1, (), ())
        best: GridPlan | None = None
        for wrap in (False, True):
            for most_columns in range(min(self.max_columns, len(entries)), 0, -1):
                plan = self._plan_with_columns(entries, most_columns, width, wrap)
                if plan is None:
                    continue
                if best is None or plan.height < best.height:
                    best = plan
        if best is not None:
            return best
        return self._one_column_plan(entries, width)

    def _plan_with_columns(
        self,
        entries: list[tuple[QtWidgets.QPushButton, str]],
        most_columns: int,
        width: int,
        wrap: bool,
    ) -> GridPlan | None:
        """
        Plan mit höchstens ``most_columns`` Spalten; None, wenn ein Text nicht passt.

        Die Zeilen werden gleichmäßig gefüllt: 5 Tasten bei höchstens 4 Spalten
        ergeben 2 Zeilen zu je 3 Spalten statt 4 + 1.
        """
        count = len(entries)
        rows = _divide_round_up(count, most_columns)
        columns = _divide_round_up(count, rows)
        cell_width = (width - (columns - 1) * GRID_SPACING) // columns
        texts: list[str] = []
        for button, label in entries:
            text = _fit(button, label, cell_width, wrap)
            if text is None:
                return None
            texts.append(text)
        return self._finish(entries, columns, texts)

    def _one_column_plan(
        self, entries: list[tuple[QtWidgets.QPushButton, str]], width: int
    ) -> GridPlan:
        """Notlösung: eine Spalte, Texte umbrochen und zu lange Wörter hart getrennt."""
        texts: list[str] = []
        for button, label in entries:
            wrapped = wrap_label(label, _fits_in(button, width), split_words=True)
            texts.append(wrapped or plain(label))
        return self._finish(entries, 1, texts)

    def _finish(
        self, entries: list[tuple[QtWidgets.QPushButton, str]], columns: int, texts: list[str]
    ) -> GridPlan:
        """Plan mit Zeilenhöhen für Spaltenzahl und Beschriftungen erstellen."""
        row_heights = []
        for start in range(0, len(entries), columns):
            end = min(start + columns, len(entries))
            tallest = 0
            for index in range(start, end):
                button = entries[index][0]
                tallest = max(tallest, needed_size(button, texts[index]).height())
            row_heights.append(tallest)
        return GridPlan(columns, tuple(texts), tuple(row_heights))

    def _arrange(self) -> None:
        """plan(width) holen, je Taste Text und Geometrie im Raster setzen, Höhe melden."""
        entries = self._visible()
        width = self.width()
        plan = self.plan(width)
        top = 0
        for row, height in enumerate(plan.rows):
            for column in range(plan.columns):
                index = row * plan.columns + column
                if index >= len(entries):
                    break
                button = entries[index][0]
                if button.text() != plan.texts[index]:
                    button.setText(plan.texts[index])
                left, right = _column_bounds(column, plan.columns, width)
                button.setGeometry(left, top, right - left, height)
            top += height + GRID_SPACING
        if plan.height != self.height():
            self.updateGeometry()

    def _changed(self) -> None:
        """Gespeicherte Pläne verwerfen und Neuanordnung anstoßen."""
        self._plans.clear()
        self.updateGeometry()
        self._timer.start()

    @override
    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        """Bei Änderungen an einer Taste neu anordnen."""
        if event.type() in REFIT_EVENTS:
            self._changed()
        return bool(super().eventFilter(watched, event))

    @override
    def changeEvent(self, event: QtCore.QEvent) -> None:
        """Bei Schrift- oder Stiländerung neu anordnen."""
        if event.type() in REFIT_EVENTS:
            self._changed()
        super().changeEvent(event)

    @override
    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """Tasten nach einer Größenänderung neu anordnen."""
        super().resizeEvent(event)
        self._arrange()

    @override
    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """Tasten beim Anzeigen anordnen."""
        super().showEvent(event)
        self._arrange()

    @override
    def hasHeightForWidth(self) -> bool:
        """Höhe hängt von der Breite ab."""
        return True

    @override
    def heightForWidth(self, width: int) -> int:
        """Nötige Höhe für die Breite."""
        return self.plan(width).height

    @override
    def sizeHint(self) -> QtCore.QSize:
        """Bevorzugte Größe mit möglichst vielen Spalten nebeneinander."""
        entries = self._visible()
        if not entries:
            return QtCore.QSize(0, 0)
        rows = _divide_round_up(len(entries), min(self.max_columns, len(entries)))
        columns = _divide_round_up(len(entries), rows)
        widest = max(needed_size(button, plain(label)).width() for button, label in entries)
        width = columns * widest + (columns - 1) * GRID_SPACING
        return QtCore.QSize(width, self.heightForWidth(width))

    @override
    def minimumSizeHint(self) -> QtCore.QSize:
        """
        Schmal genug für jede Spalte: notfalls werden Wörter hart getrennt.

        Eine Mindestbreite aus dem längsten Wort würde bei großer Schrift in
        einer schmalen Spalte den ganzen Inhalt seitlich abschneiden.
        """
        entries = self._visible()
        if not entries:
            return QtCore.QSize(0, 0)
        width = max(needed_size(button, MIN_PIECE).width() for button, _label in entries)
        return QtCore.QSize(width, self.heightForWidth(width))


def _divide_round_up(total: int, size: int) -> int:
    """Ganzzahlige Division mit Aufrunden, z. B. 7 Tasten in Gruppen zu 3 → 3 Gruppen."""
    groups = total // size
    if total % size != 0:
        groups += 1
    return groups


def _column_bounds(column: int, columns: int, width: int) -> tuple[int, int]:
    """Linker und rechter Rand der Spalte ``column``; Rundungsreste verteilen sich gleichmäßig."""
    step = width + GRID_SPACING
    left = column * step // columns
    right = (column + 1) * step // columns - GRID_SPACING
    return left, right


def _fits_in(button: QtWidgets.QPushButton, width: int) -> Callable[[str], bool]:
    """Prüffunktion, ob ein Text in die Breite der Taste passt."""
    return lambda text: needed_size(button, text).width() <= width


def _fit(button: QtWidgets.QPushButton, label: str, width: int, wrap: bool) -> str | None:
    """Text für ``button`` in der Breite ``width``: einzeilig, mit ``wrap`` auch umbrochen."""
    fits = _fits_in(button, width)
    if fits(plain(label)):
        return plain(label)
    if not wrap:
        return None
    return wrap_label(label, fits)
