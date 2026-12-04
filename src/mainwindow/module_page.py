"""Modulbereich des Startfensters: Modulwahl und Funktionen als große Schaltflächen (Kap. 7.2)."""

from typing import override

from PyQt6 import QtCore, QtGui, QtWidgets

from grundrechner.mod_calcbase import BranchFunction, BranchModule

PAGE_MARGIN = 22
PAGE_SPACING = 12
LIST_SPACING = 10
SWITCH_SPACING = 4
BUTTON_MARGINS = (18, 10, 18, 12)
MODE_BUTTON_HEIGHT = 44
SCROLLBAR_GAP = 6


def make_label(text: str, role: str, parent: QtWidgets.QWidget | None = None) -> QtWidgets.QLabel:
    """Beschriftung mit Stilrolle für Modulseiten."""
    label = QtWidgets.QLabel(text, parent)
    label.setProperty("role", role)
    label.setWordWrap(True)
    return label


class FlowLayout(QtWidgets.QLayout):
    """Ordnet Elemente zeilenweise und zentriert an; reicht die Breite nicht, folgt eine Zeile."""

    def __init__(self, parent: QtWidgets.QWidget | None = None, spacing: int = 0) -> None:
        """Leeres Fließlayout mit Abstand anlegen."""
        super().__init__(parent)
        self._items: list[QtWidgets.QLayoutItem] = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    @override
    def addItem(self, item: QtWidgets.QLayoutItem) -> None:
        """Element am Ende anfügen."""
        self._items.append(item)

    @override
    def count(self) -> int:
        """Anzahl der Elemente."""
        return len(self._items)

    @override
    def itemAt(self, index: int) -> QtWidgets.QLayoutItem | None:
        """Element an der Stelle; None außerhalb des Bereichs."""
        return self._items[index] if 0 <= index < len(self._items) else None

    @override
    def takeAt(self, index: int) -> QtWidgets.QLayoutItem | None:
        """Element an der Stelle entfernen und zurückgeben; None außerhalb."""
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    @override
    def expandingDirections(self) -> QtCore.Qt.Orientation:
        """Layout dehnt sich in keine Richtung aus."""
        return QtCore.Qt.Orientation(0)

    @override
    def hasHeightForWidth(self) -> bool:
        """Höhe hängt von der Breite ab."""
        return True

    @override
    def heightForWidth(self, width: int) -> int:
        """Nötige Höhe für die Breite, ohne etwas zu verschieben."""
        return self._arrange(QtCore.QRect(0, 0, width, 0), apply=False)

    @override
    def setGeometry(self, rect: QtCore.QRect) -> None:
        """Elemente in der neuen Fläche anordnen."""
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    @override
    def sizeHint(self) -> QtCore.QSize:
        """Bevorzugte Größe: alle Elemente in einer Zeile."""
        hints = [item.sizeHint() for item in self._visible()]
        width = sum(hint.width() for hint in hints) + self.spacing() * max(0, len(hints) - 1)
        height = max((hint.height() for hint in hints), default=0)
        return QtCore.QSize(width, height) + self._margin_size()

    @override
    def minimumSize(self) -> QtCore.QSize:
        """Mindestgröße: das größte einzelne Element."""
        size = QtCore.QSize(0, 0)
        for item in self._visible():
            size = size.expandedTo(item.minimumSize())
        return size + self._margin_size()

    def _visible(self) -> list[QtWidgets.QLayoutItem]:
        """Sichtbare Elemente."""
        return [item for item in self._items if not item.isEmpty()]

    def _margin_size(self) -> QtCore.QSize:
        """Ränder als Größe."""
        margins = self.contentsMargins()
        return QtCore.QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )

    def _arrange(self, rect: QtCore.QRect, apply: bool) -> int:
        """Füllt Zeilen nach sizeHint, zentriert sie; apply=False misst nur die Höhe."""
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        spacing = self.spacing()
        rows: list[list[tuple[QtWidgets.QLayoutItem, QtCore.QSize]]] = []
        row_width = 0
        for item in self._visible():
            hint = item.sizeHint()
            hint.setWidth(min(hint.width(), max(area.width(), 1)))
            if rows and row_width + spacing + hint.width() <= area.width():
                rows[-1].append((item, hint))
                row_width += spacing + hint.width()
            else:
                rows.append([(item, hint)])
                row_width = hint.width()
        top = area.top()
        for row in rows:
            width = sum(hint.width() for _item, hint in row) + spacing * (len(row) - 1)
            height = max(hint.height() for _item, hint in row)
            left = area.left() + max(0, (area.width() - width) // 2)
            for item, hint in row:
                if apply:
                    item.setGeometry(QtCore.QRect(left, top, hint.width(), height))
                left += hint.width() + spacing
            top += height + spacing
        used = top - spacing if rows else top
        return used - rect.top() + margins.bottom()


class ModuleSwitch(QtWidgets.QWidget):
    """Wahlschalter für die Branchenmodule; bricht bei großer Schrift in weitere Zeilen um."""

    selected = QtCore.pyqtSignal(int)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """Umschalter für die Module als Tastengruppe mit Fließlayout anlegen."""
        super().__init__(parent)
        self.setObjectName("wdg_module_switch")
        self.buttons: list[QtWidgets.QPushButton] = []
        self.group = QtWidgets.QButtonGroup(self)
        self.group.setExclusive(True)
        self.group.idClicked.connect(self.selected)
        self.lay_switch = FlowLayout(self, SWITCH_SPACING)
        policy = QtWidgets.QSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Preferred
        )
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def add(self, name: str, title: str) -> QtWidgets.QPushButton:
        """Umschalter für ein Modul anhängen."""
        button = QtWidgets.QPushButton(title)
        button.setObjectName(f"btn_module_{name}")
        button.setProperty("role", "module")
        button.setCheckable(True)
        button.setToolTip(title)
        button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.group.addButton(button, len(self.buttons))
        self.lay_switch.addWidget(button)
        self.buttons.append(button)
        return button

    def set_current(self, index: int) -> None:
        """Den Umschalter der sichtbaren Modulseite markieren."""
        button = self.group.button(index)
        if button is not None:
            button.setChecked(True)


class FunctionButton(QtWidgets.QPushButton):
    """Große Schaltfläche mit Titel und kleinerer Kurzbeschreibung einer Branchenfunktion."""

    def __init__(
        self, function: BranchFunction, parent: QtWidgets.QWidget | None = None
    ) -> None:
        """Funktionstaste mit Titel und Beschreibung der Funktion bauen."""
        super().__init__(parent)
        self.function = function
        self.setObjectName(f"btn_function_{function.key}")
        self.setProperty("role", "function")
        self.setAccessibleName(function.title)
        self.setAccessibleDescription(function.description)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        policy = QtWidgets.QSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred
        )
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(*BUTTON_MARGINS)
        layout.setSpacing(2)
        self.lbl_title = make_label(function.title, "function-title", self)
        self.lbl_description = make_label(function.description, "function-description", self)
        for label in (self.lbl_title, self.lbl_description):
            label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(label)
        self.lbl_description.setVisible(bool(function.description))

    @override
    def sizeHint(self) -> QtCore.QSize:
        """Bevorzugte Größe des inneren Layouts."""
        return self.layout().sizeHint()

    @override
    def minimumSizeHint(self) -> QtCore.QSize:
        """Mindestgröße des inneren Layouts."""
        return self.layout().minimumSize()

    @override
    def hasHeightForWidth(self) -> bool:
        """Höhe hängt von der Breite ab."""
        return True

    @override
    def heightForWidth(self, width: int) -> int:
        """Nötige Höhe für die Breite."""
        return int(self.layout().totalHeightForWidth(width))


class ModulePage(QtWidgets.QWidget):
    """
    Seite eines Branchenmoduls im Modulbereich des Hauptfensters.

    Zeigt den Modultitel, bei Modulen mit ``modes`` einen Umschalter und die
    Funktionen als große Schaltflächen. ``function_clicked`` meldet die
    gewählte Funktion, ``mode_changed`` den neu gewählten Modus.
    """

    function_clicked = QtCore.pyqtSignal(object)
    mode_changed = QtCore.pyqtSignal(str)

    def __init__(
        self,
        module: BranchModule,
        mode: str | None = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        """Modulseite mit Titel, Modusumschalter und Funktionsliste aufbauen."""
        super().__init__(parent)
        self.module = module
        self.mode = mode
        self.buttons: dict[str, FunctionButton] = {}
        self.mode_buttons: dict[str, QtWidgets.QPushButton] = {}
        self._functions: tuple[BranchFunction, ...] = ()
        self._fit_list = False
        self.wdg_extra: QtWidgets.QWidget | None = None
        self.setObjectName(f"page_{module.key}")

        self.lay_page = QtWidgets.QVBoxLayout(self)
        self.lay_page.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN, PAGE_MARGIN)
        self.lay_page.setSpacing(PAGE_SPACING)
        self.lbl_title = make_label(module.title, "heading")
        self.lay_page.addWidget(self.lbl_title)
        if module.modes:
            self._build_mode_switch(module.modes)
        self.lay_page.addWidget(make_label("FUNKTIONEN", "section"))

        self.scr_functions = QtWidgets.QScrollArea()
        self.scr_functions.setProperty("role", "functions")
        self.scr_functions.setWidgetResizable(True)
        self.scr_functions.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scr_functions.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.wdg_function_list = QtWidgets.QWidget()
        self.wdg_function_list.setObjectName("wdg_function_list")
        self.lay_functions = QtWidgets.QVBoxLayout(self.wdg_function_list)
        self.lay_functions.setContentsMargins(0, 0, SCROLLBAR_GAP, 0)
        self.lay_functions.setSpacing(LIST_SPACING)
        self.scr_functions.setWidget(self.wdg_function_list)
        self.lay_page.addWidget(self.scr_functions, 1)
        self.set_functions(module.functions(mode))

    def _build_mode_switch(self, modes: tuple[str, ...]) -> None:
        """Umschalttasten für die Modi des Moduls anlegen."""
        self.lay_page.addWidget(make_label("MODUS", "section"))
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(LIST_SPACING)
        group = QtWidgets.QButtonGroup(self)
        group.setExclusive(True)
        for index, mode in enumerate(modes):
            button = QtWidgets.QPushButton(mode)
            button.setObjectName(f"btn_mode_{index}")
            button.setProperty("role", "mode")
            button.setCheckable(True)
            button.setChecked(mode == self.mode)
            button.setMinimumHeight(MODE_BUTTON_HEIGHT)
            button.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed
            )
            button.setToolTip(f"Funktionen für {mode}")
            group.addButton(button)
            button.toggled.connect(self._mode_toggled)
            row.addWidget(button)
            self.mode_buttons[mode] = button
        self.lay_page.addLayout(row)

    def functions(self) -> tuple[BranchFunction, ...]:
        """Die Funktionen, die gerade als Schaltflächen angezeigt werden."""
        return self._functions

    def set_functions(self, functions: tuple[BranchFunction, ...]) -> None:
        """Schaltflächen für ``functions`` neu aufbauen (z. B. nach Moduswechsel)."""
        for button in self.buttons.values():
            self.lay_functions.removeWidget(button)
            button.setParent(None)
            button.deleteLater()
        while self.lay_functions.count():
            self.lay_functions.takeAt(0)
        self.buttons = {}
        self._functions = tuple(functions)
        for function in self._functions:
            button = FunctionButton(function)
            button.clicked.connect(self._button_clicked)
            self.lay_functions.addWidget(button)
            self.buttons[function.key] = button
        self.lay_functions.addStretch(1)
        self._fit_function_list()

    def add_extra(self, title: str, widget: QtWidgets.QWidget) -> None:
        """
        Bereich unter der Funktionsliste, z. B. das Kursdiagramm.

        Beide teilen sich den Platz; die Liste wird nie höher als ihre
        Schaltflächen, den Rest erhält der Zusatzbereich.
        """
        self._fit_list = True
        self.wdg_extra = widget
        self.lay_page.addWidget(make_label(title, "section"))
        self.lay_page.addWidget(widget, 1)
        self._fit_function_list()

    def free_top(self) -> int:
        """
        Oberkante des freien Teils der Seite (y in Seitenkoordinaten), z. B. für die Nebenrechnung.

        Das ist die Stelle unter der letzten Funktionsschaltfläche, höchstens das
        untere Ende der Funktionsliste. Mit Zusatzbereich ist nichts frei; dann
        gilt die Oberkante des Zusatzbereichs (beim Finanzrechner das Kursdiagramm).
        """
        if self.wdg_extra is not None:
            return self.wdg_extra.mapTo(self, QtCore.QPoint(0, 0)).y()
        viewport = self.scr_functions.viewport()
        ends = (button.geometry().bottom() + 1 for button in self.buttons.values())
        bottom = max(ends, default=0)
        end = self.wdg_function_list.mapTo(self, QtCore.QPoint(0, bottom)).y()
        limit = viewport.mapTo(self, QtCore.QPoint(0, viewport.height())).y()
        return min(end, limit) + PAGE_SPACING

    def _fit_function_list(self) -> None:
        """Mit Zusatzbereich ist die Funktionsliste nur so hoch wie ihre Schaltflächen."""
        if not self._fit_list:
            return
        width = self.scr_functions.viewport().width()
        needed = self.lay_functions.totalHeightForWidth(max(width, 1))
        self.scr_functions.setMaximumHeight(needed + 2 * self.scr_functions.frameWidth())

    @override
    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """Funktionsliste nach einer Größenänderung einpassen."""
        super().resizeEvent(event)
        self._fit_function_list()

    def _button_clicked(self) -> None:
        """Funktion der angeklickten Taste melden."""
        button = self.sender()
        if isinstance(button, FunctionButton):
            self.function_clicked.emit(button.function)

    def _mode_toggled(self, checked: bool) -> None:
        """Neuen Modus übernehmen, Funktionen tauschen und den Wechsel melden."""
        button = self.sender()
        mode = next((name for name, item in self.mode_buttons.items() if item is button), None)
        if not checked or mode is None or mode == self.mode:
            return
        self.mode = mode
        self.set_functions(self.module.functions(mode))
        self.mode_changed.emit(mode)
