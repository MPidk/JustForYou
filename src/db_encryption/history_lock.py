"""
Schloss vor der Ergebnisliste (/F50/).

Das Programm startet ohne Passwortabfrage. Die Ergebnisliste zeigt so lange
ein Schloss mit Passwortfeld darunter, bis sie entsperrt ist. Beim ersten Start
(noch keine Datenbank) wird an derselben Stelle das Passwort festgelegt. Ändern
lässt sich das Passwort danach nicht mehr.
"""

from pathlib import Path
from typing import override

from config import MAX_DECRYPT_TRYS, MIN_PASSWORD_LENGTH, NOTIFY_MAX_DECRYPT_TRY
from PyQt6 import QtCore, QtGui, QtWidgets
from sqlcipher3 import dbapi2 as sqlite

from database.storage import create_database, database_path, open_database
from eingabemodul.widgets import FIELD_MIN_HEIGHT, make_button, make_label, set_state

LOCKED_TITLE = "Ergebnisliste gesperrt"
SETUP_TITLE = "Ergebnisliste einrichten"
LOCKED_HINT = (
    "Zum Anzeigen bitte das Passwort eingeben. Rechnen geht auch ohne; neue "
    "Berechnungen landen in der Ergebnisliste, sobald sie entsperrt ist."
)
SETUP_HINT = (
    "Die Ergebnisliste wird verschlüsselt gespeichert. Bitte ein Passwort festlegen "
    "(mindestens {length} Zeichen). Es lässt sich später nicht ändern, und ohne das "
    "Passwort lässt sich die Ergebnisliste nicht mehr öffnen."
)
LOCK_WIDTH = 64
LOCK_HEIGHT = 80
FIELD_MAX_WIDTH = 320


def password_problem(password: str, confirmation: str) -> str | None:
    """Fehlermeldung für ein neues Passwort oder None, wenn es verwendet werden kann."""
    if not password:
        return "Bitte ein Passwort eingeben."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Das Passwort muss mindestens {MIN_PASSWORD_LENGTH} Zeichen lang sein."
    if "\x00" in password:
        return "Das Passwort enthält ein ungültiges Zeichen."
    if password != confirmation:
        return "Die Passwörter stimmen nicht überein."
    return None


class LockIcon(QtWidgets.QWidget):
    """Gezeichnetes Vorhängeschloss in der Textfarbe des Stils."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("wdg_lock_icon")
        self.setFixedSize(LOCK_WIDTH, LOCK_HEIGHT)
        self.setAccessibleName("Schloss")

    @override
    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        color = self.palette().color(QtGui.QPalette.ColorRole.WindowText)
        width, height = float(self.width()), float(self.height())
        stroke = width * 0.12
        painter.setPen(QtGui.QPen(color, stroke))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        shackle = QtCore.QRectF(width * 0.22, stroke / 2, width * 0.56, height * 0.6)
        painter.drawArc(shackle, 0, 180 * 16)
        middle = shackle.top() + shackle.height() / 2
        bottom = height * 0.45
        for x in (shackle.left(), shackle.right()):
            painter.drawLine(QtCore.QPointF(x, middle), QtCore.QPointF(x, bottom))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(color)
        body = QtCore.QRectF(0, bottom, width, height - bottom)
        painter.drawRoundedRect(body, width * 0.14, width * 0.14)
        painter.setBrush(self.palette().color(QtGui.QPalette.ColorRole.Window))
        hole = width * 0.16
        center = QtCore.QPointF(width / 2, bottom + (height - bottom) * 0.45)
        painter.drawEllipse(center, hole / 2, hole / 2)
        painter.end()


class HistoryLock(QtWidgets.QFrame):
    """
    Schloss mit Passwortfeld anstelle der Ergebnisliste.

    Mit dem richtigen Passwort meldet ``unlocked`` die geöffnete Verbindung.
    Gibt es noch keine Datenbank, legt das Feld sie mit einem neuen Passwort
    an (zweimal eingeben). Fehler erscheinen direkt unter dem Feld. Nach
    ``MAX_DECRYPT_TRYS`` falschen Passwörtern wird die Ergebnisliste wie bisher
    gelöscht; ab ``NOTIFY_MAX_DECRYPT_TRY`` steht vorher eine Warnung da.
    """

    unlocked = QtCore.pyqtSignal(object)

    def __init__(self, path: Path | None = None, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("frm_history_lock")
        self.db_path = path or database_path()
        self.tries = 0
        self._build()
        self.refresh_mode()

    def _build(self) -> None:
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(1)
        column = QtWidgets.QVBoxLayout()
        column.setSpacing(12)
        self.icon = LockIcon()
        column.addWidget(self.icon, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        self.lbl_lock_title = make_label("lbl_lock_title", role="heading")
        self.lbl_lock_title.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(self.lbl_lock_title)
        self.lbl_lock_hint = make_label("lbl_lock_hint", role="hint")
        self.lbl_lock_hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(self.lbl_lock_hint)

        self.le_password = self._password_field("le_password", "Passwort")
        column.addWidget(self.le_password)
        self.le_password_confirm = self._password_field(
            "le_password_confirm", "Passwort wiederholen"
        )
        column.addWidget(self.le_password_confirm)
        self.cb_show = QtWidgets.QCheckBox("Passwort anzeigen")
        self.cb_show.setObjectName("cb_show")
        self.cb_show.toggled.connect(self._toggle_password_visibility)
        column.addWidget(self.cb_show)
        self.btn_unlock = make_button("btn_unlock", "Entsperren", "primary")
        self.btn_unlock.setAutoDefault(False)
        self.btn_unlock.clicked.connect(self.submit)
        column.addWidget(self.btn_unlock)
        self.lbl_lock_error = make_label("lbl_lock_error")
        self.lbl_lock_error.setProperty("state", "error")
        self.lbl_lock_error.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        self.lbl_lock_error.hide()
        column.addWidget(self.lbl_lock_error)

        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        holder = QtWidgets.QWidget()
        holder.setObjectName("wdg_lock_column")
        holder.setLayout(column)
        holder.setMaximumWidth(FIELD_MAX_WIDTH)
        row.addWidget(holder, 4)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)

    def _password_field(self, name: str, placeholder: str) -> QtWidgets.QLineEdit:
        field = QtWidgets.QLineEdit()
        field.setObjectName(name)
        field.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        field.setPlaceholderText(placeholder)
        field.setAccessibleName(placeholder)
        field.setMinimumHeight(FIELD_MIN_HEIGHT)
        field.returnPressed.connect(self.submit)
        return field

    def setup_mode(self) -> bool:
        """True, solange es noch keine Ergebnisliste gibt und ein Passwort festzulegen ist."""
        return not self.db_path.is_file()

    def refresh_mode(self) -> None:
        """Texte und Felder passend zu „entsperren“ oder „Passwort festlegen“."""
        setup = self.setup_mode()
        self.lbl_lock_title.setText(SETUP_TITLE if setup else LOCKED_TITLE)
        self.lbl_lock_hint.setText(
            SETUP_HINT.format(length=MIN_PASSWORD_LENGTH) if setup else LOCKED_HINT
        )
        self.le_password_confirm.setVisible(setup)
        self.btn_unlock.setText("Passwort festlegen" if setup else "Entsperren")
        self.le_password.clear()
        self.le_password_confirm.clear()
        self._hide_error()

    def _toggle_password_visibility(self, visible: bool) -> None:
        mode = (
            QtWidgets.QLineEdit.EchoMode.Normal
            if visible
            else QtWidgets.QLineEdit.EchoMode.Password
        )
        self.le_password.setEchoMode(mode)
        self.le_password_confirm.setEchoMode(mode)

    def submit(self) -> bool:
        """„Entsperren“ bzw. „Passwort festlegen“; True, wenn die Liste jetzt offen ist."""
        if self.setup_mode():
            return self._create()
        return self._unlock()

    def _create(self) -> bool:
        password = self.le_password.text()
        problem = password_problem(password, self.le_password_confirm.text())
        if problem is not None:
            self.le_password_confirm.clear()
            self._show_error(problem, self.le_password)
            return False
        try:
            connection = create_database(self.db_path, password)
        except (OSError, ValueError, sqlite.DatabaseError) as error:
            self._show_error(f"Die Ergebnisliste konnte nicht angelegt werden: {error}")
            return False
        self._open(connection)
        return True

    def _unlock(self) -> bool:
        password = self.le_password.text()
        if not password:
            self._show_error("Bitte das Passwort eingeben.", self.le_password)
            return False
        try:
            connection = open_database(self.db_path, password)
        except (sqlite.Error, OSError) as error:
            self._show_error(
                f"Die Ergebnisliste konnte nicht geöffnet werden (kein Passwortfehler): {error}"
            )
            return False
        if connection is not None:
            self._open(connection)
            return True
        self.tries += 1
        if self.tries >= MAX_DECRYPT_TRYS:
            self.db_path.unlink(missing_ok=True)
            self.tries = 0
            self.refresh_mode()
            self._show_error(
                "Das Passwort wurde zu oft falsch eingegeben. Die Ergebnisliste wurde "
                "gelöscht. Bitte ein neues Passwort festlegen."
            )
            return False
        message = "Passwort falsch."
        if self.tries >= NOTIFY_MAX_DECRYPT_TRY:
            message += (
                " ACHTUNG: Bei der nächsten falschen Eingabe wird die Ergebnisliste gelöscht."
            )
        self.le_password.clear()
        self._show_error(message, self.le_password)
        return False

    def _open(self, connection: sqlite.Connection) -> None:
        self.tries = 0
        self.le_password.clear()
        self.le_password_confirm.clear()
        self.cb_show.setChecked(False)
        self._hide_error()
        self.unlocked.emit(connection)

    def _show_error(self, message: str, field: QtWidgets.QLineEdit | None = None) -> None:
        self.lbl_lock_error.setText(message)
        self.lbl_lock_error.show()
        if field is not None:
            set_state(field, "error")
            field.setFocus()

    def _hide_error(self) -> None:
        self.lbl_lock_error.clear()
        self.lbl_lock_error.hide()
        set_state(self.le_password, "")
        set_state(self.le_password_confirm, "")
