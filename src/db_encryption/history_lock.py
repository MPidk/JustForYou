"""
Schloss vor der Ergebnisliste (/F50/).

Das Programm startet ohne Passwortabfrage. Die Ergebnisliste zeigt so lange
ein Schloss mit Passwortfeld darunter, bis sie entsperrt ist. Beim ersten Start
(noch keine Datenbank) wird an derselben Stelle das Passwort festgelegt. Ändern
lässt sich das Passwort danach nicht mehr.

Bei einer Auslieferung hat unser Kunde das Passwort im Konfigurator gesetzt
(``lieferung.json``, nur als Hash). Dann wird nichts festgelegt: Das
eingegebene Passwort muss zum Hash passen, und beim ersten Mal legt es die
Ergebnisliste an. Die Wartezeiten gelten dabei ebenso.

Nach ``MAX_DECRYPT_TRYS`` falschen Passwörtern folgt vor jedem weiteren Versuch
eine Wartezeit (``DECRYPT_WAIT_SECONDS``: 30 s, 1 min, danach je 5 min). Gelöscht
wird nichts. Fehlversuche und Sperrzeit stehen in der Einstellungsdatei neben der
Ergebnisliste und gelten deshalb auch nach einem Neustart weiter.
"""

import math
import time
from pathlib import Path
from typing import override

from config import (
    DECRYPT_WAIT_SECONDS,
    MAX_DECRYPT_TRYS,
    MIN_PASSWORD_LENGTH,
    NOTIFY_MAX_DECRYPT_TRY,
)
from PyQt6 import QtCore, QtGui, QtWidgets, uic
from sqlcipher3 import dbapi2 as sqlite

from auslieferung.delivery import PasswordHash
from database.storage import SETTINGS_FILE, create_database, database_path, open_database
from eingabemodul.widgets import set_state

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
PRESET_HINT = (
    "Zum Einrichten bitte das Passwort eingeben, das Sie von Ihrem Anbieter erhalten haben. "
    "Rechnen geht auch ohne; neue Berechnungen landen in der Ergebnisliste, sobald sie "
    "entsperrt ist."
)
WAIT_MESSAGE = "Das Passwort wurde zu oft falsch eingegeben. Nächster Versuch in {time}."
LOCK_WIDTH = 64
LOCK_HEIGHT = 80
UI_FILE = Path(__file__).resolve().parent / "ui" / "history_lock.ui"
SETTING_TRIES = "schloss/fehlversuche"
SETTING_LOCKED_UNTIL = "schloss/gesperrt_bis"
TICK_MS = 1000


def now() -> float:
    """Aktuelle Zeit in Sekunden (eigene Funktion, damit Tests die Uhr ersetzen können)."""
    return time.time()


def wait_seconds(tries: int) -> int:
    """Wartezeit nach ``tries`` falschen Passwörtern: vor ``MAX_DECRYPT_TRYS`` keine."""
    if tries < MAX_DECRYPT_TRYS:
        return 0
    step = min(tries - MAX_DECRYPT_TRYS, len(DECRYPT_WAIT_SECONDS) - 1)
    return DECRYPT_WAIT_SECONDS[step]


def format_wait(seconds: int) -> str:
    """Restzeit für den Countdown als „m:ss“."""
    minutes, rest = divmod(max(seconds, 0), 60)
    return f"{minutes}:{rest:02d}"


def wait_text(seconds: int) -> str:
    """Wartezeit in Worten, z. B. „30 Sekunden“, „1 Minute“, „5 Minuten“."""
    if seconds < 60 or seconds % 60:
        return f"{seconds} Sekunden"
    minutes = seconds // 60
    return "1 Minute" if minutes == 1 else f"{minutes} Minuten"


def _stored_number(settings: QtCore.QSettings, key: str) -> float:
    """Zahl aus den Einstellungen; fehlt sie oder ist sie unlesbar, 0."""
    try:
        return float(settings.value(key, 0))
    except (TypeError, ValueError):
        return 0.0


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
        """Schlosssymbol in fester Größe anlegen."""
        super().__init__(parent)
        self.setObjectName("wdg_lock_icon")
        self.setFixedSize(LOCK_WIDTH, LOCK_HEIGHT)
        self.setAccessibleName("Schloss")

    @override
    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        """Schloss aus Bügel und Körper in der Textfarbe zeichnen."""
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
    an (zweimal eingeben). Mit ``password`` (Hash aus der Lieferung) entfällt
    das: Nur ein dazu passendes Passwort entsperrt bzw. legt die Datenbank beim
    ersten Mal an. Fehler erscheinen direkt unter dem Feld. Ab
    ``MAX_DECRYPT_TRYS`` falschen Passwörtern sind Feld und Knopf für die
    Wartezeit gesperrt, darunter läuft die Restzeit; ab ``NOTIFY_MAX_DECRYPT_TRY``
    kündigt die Fehlermeldung die Wartezeit vorher an.
    """

    unlocked = QtCore.pyqtSignal(object)

    wdg_lock_icon: LockIcon
    lbl_lock_title: QtWidgets.QLabel
    lbl_lock_hint: QtWidgets.QLabel
    le_password: QtWidgets.QLineEdit
    le_password_confirm: QtWidgets.QLineEdit
    cb_show: QtWidgets.QCheckBox
    btn_unlock: QtWidgets.QPushButton
    lbl_lock_error: QtWidgets.QLabel

    def __init__(
        self,
        path: Path | None = None,
        parent: QtWidgets.QWidget | None = None,
        *,
        password: PasswordHash | None = None,
    ) -> None:
        """Sperrseite aufbauen, Fehlversuche und Sperrzeit aus den Einstellungen laden."""
        super().__init__(parent)
        self.setObjectName("frm_history_lock")
        self.db_path = path or database_path()
        self.preset_password = password
        self.settings = QtCore.QSettings(
            str(self.db_path.with_name(SETTINGS_FILE)), QtCore.QSettings.Format.IniFormat
        )
        self.tries = int(_stored_number(self.settings, SETTING_TRIES))
        self.locked_until = _stored_number(self.settings, SETTING_LOCKED_UNTIL)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)
        self._build()
        self.refresh_mode()
        self.tick()

    def _build(self) -> None:
        """Aufbau aus ``ui/history_lock.ui``; hier nur noch die Verbindungen."""
        uic.loadUi(str(UI_FILE), self)
        self.icon = self.wdg_lock_icon
        for field in (self.le_password, self.le_password_confirm):
            field.returnPressed.connect(self.submit)
        self.cb_show.toggled.connect(self._toggle_password_visibility)
        self.btn_unlock.clicked.connect(self.submit)

    def setup_mode(self) -> bool:
        """True, solange es noch keine Ergebnisliste gibt und ein Passwort festzulegen ist."""
        return self.preset_password is None and not self.db_path.is_file()

    def refresh_mode(self) -> None:
        """Texte und Felder passend zu „entsperren“ oder „Passwort festlegen“."""
        setup = self.setup_mode()
        self.lbl_lock_title.setText(SETUP_TITLE if setup else LOCKED_TITLE)
        if setup:
            hint = SETUP_HINT.format(length=MIN_PASSWORD_LENGTH)
        elif self.preset_password is not None and not self.db_path.is_file():
            hint = PRESET_HINT
        else:
            hint = LOCKED_HINT
        self.lbl_lock_hint.setText(hint)
        self.le_password_confirm.setVisible(setup)
        self.btn_unlock.setText("Passwort festlegen" if setup else "Entsperren")
        self.le_password.clear()
        self.le_password_confirm.clear()
        self._hide_error()

    def _toggle_password_visibility(self, visible: bool) -> None:
        """Passwortfelder im Klartext oder verdeckt zeigen."""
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
        """Neue verschlüsselte Ergebnisliste mit dem eingegebenen Passwort anlegen."""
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

    def remaining(self) -> int:
        """Restliche Wartezeit in ganzen Sekunden (0 = Eingabe frei)."""
        if self.setup_mode():
            return 0
        return max(math.ceil(self.locked_until - now()), 0)

    def tick(self) -> None:
        """Während der Wartezeit Feld und Knopf sperren und die Restzeit zeigen."""
        remaining = self.remaining()
        self.le_password.setEnabled(remaining == 0)
        self.btn_unlock.setEnabled(remaining == 0)
        if remaining > 0:
            self._show_error(WAIT_MESSAGE.format(time=format_wait(remaining)))
            if not self.timer.isActive():
                self.timer.start()
            return
        if self.timer.isActive():
            self.timer.stop()
            self._hide_error()
            self.le_password.setFocus()

    def _save_state(self) -> None:
        """Fehlversuche und Sperrzeit speichern bzw. nach Erfolg löschen."""
        if self.tries == 0:
            self.settings.remove("schloss")
        else:
            self.settings.setValue(SETTING_TRIES, self.tries)
            self.settings.setValue(SETTING_LOCKED_UNTIL, self.locked_until)
        self.settings.sync()

    def _unlock(self) -> bool:
        """Ergebnisliste mit dem Passwort öffnen; Fehlversuche zählen und ggf. sperren."""
        if self.remaining() > 0:
            self.tick()
            return False
        password = self.le_password.text()
        if not password:
            self._show_error("Bitte das Passwort eingeben.", self.le_password)
            return False
        try:
            connection = self._connect(password)
        except (sqlite.Error, OSError, ValueError) as error:
            self._show_error(
                f"Die Ergebnisliste konnte nicht geöffnet werden (kein Passwortfehler): {error}"
            )
            return False
        if connection is not None:
            self._open(connection)
            return True
        self.tries += 1
        wait = wait_seconds(self.tries)
        self.locked_until = now() + wait if wait else 0.0
        self._save_state()
        self.le_password.clear()
        if wait:
            set_state(self.le_password, "error")
            self.tick()
            return False
        message = "Passwort falsch."
        if self.tries >= NOTIFY_MAX_DECRYPT_TRY:
            following = wait_text(wait_seconds(self.tries + 1))
            message += f" Bei der nächsten falschen Eingabe folgt eine Wartezeit von {following}."
        self._show_error(message, self.le_password)
        return False

    def _connect(self, password: str) -> sqlite.Connection | None:
        """
        Verbindung mit ``password``; None, wenn es falsch ist.

        Mit vorgegebenem Passwort zählt zuerst der Hash. Passt er und gibt es
        noch keine Ergebnisliste, wird sie mit diesem Passwort angelegt.
        """
        preset = self.preset_password
        if preset is None:
            return open_database(self.db_path, password)
        if not preset.matches(password):
            return None
        if not self.db_path.is_file():
            return create_database(self.db_path, password)
        return open_database(self.db_path, password)

    def _open(self, connection: sqlite.Connection) -> None:
        """Zähler zurücksetzen, Felder leeren und die geöffnete Verbindung melden."""
        self.tries = 0
        self.locked_until = 0.0
        self._save_state()
        self.le_password.clear()
        self.le_password_confirm.clear()
        self.cb_show.setChecked(False)
        self._hide_error()
        self.unlocked.emit(connection)

    def _show_error(self, message: str, field: QtWidgets.QLineEdit | None = None) -> None:
        """Fehlermeldung zeigen, Feld ggf. als fehlerhaft markieren und fokussieren."""
        self.lbl_lock_error.setText(message)
        self.lbl_lock_error.show()
        if field is not None:
            set_state(field, "error")
            field.setFocus()

    def _hide_error(self) -> None:
        """Fehlermeldung und Fehlermarkierung der Passwortfelder entfernen."""
        self.lbl_lock_error.clear()
        self.lbl_lock_error.hide()
        set_state(self.le_password, "")
        set_state(self.le_password_confirm, "")
