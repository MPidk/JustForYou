"""Schloss der Ergebnisliste: Passwortregeln und Wartezeit nach Fehlversuchen (/T72/)."""

import pytest
from config import MIN_PASSWORD_LENGTH

from db_encryption.history_lock import format_wait, password_problem, wait_seconds, wait_text


@pytest.mark.parametrize(
    ("passwort", "wiederholung", "meldung"),
    [
        ("", "", "Bitte ein Passwort eingeben."),
        ("abc", "abc", f"mindestens {MIN_PASSWORD_LENGTH} Zeichen"),
        ("abcd", "abce", "stimmen nicht überein"),
        ("ab\x00d", "ab\x00d", "ungültiges Zeichen"),
    ],
)
def test_ungueltiges_passwort(passwort, wiederholung, meldung):
    assert meldung in password_problem(passwort, wiederholung)


def test_gueltiges_passwort():
    assert password_problem("abcd", "abcd") is None


@pytest.mark.parametrize(
    ("fehlversuche", "sekunden"), [(2, 0), (3, 30), (4, 60), (5, 300), (9, 300)]
)
def test_t72_wartezeit_ab_dem_dritten_falschen_passwort(fehlversuche, sekunden):
    assert wait_seconds(fehlversuche) == sekunden


@pytest.mark.parametrize(
    ("sekunden", "countdown", "text"),
    [(30, "0:30", "30 Sekunden"), (60, "1:00", "1 Minute"), (300, "5:00", "5 Minuten")],
)
def test_wartezeit_als_countdown_und_in_worten(sekunden, countdown, text):
    assert (format_wait(sekunden), wait_text(sekunden)) == (countdown, text)
