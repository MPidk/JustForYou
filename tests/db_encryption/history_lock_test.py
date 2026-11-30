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
def test_password_problem_should_name_problem_of_invalid_password(passwort, wiederholung, meldung):
    assert meldung in password_problem(passwort, wiederholung)


def test_password_problem_should_return_none_for_valid_password():
    assert password_problem("abcd", "abcd") is None


@pytest.mark.parametrize(
    ("fehlversuche", "sekunden"), [(2, 0), (3, 30), (4, 60), (5, 300), (9, 300)]
)
def test_wait_seconds_should_start_waiting_from_third_wrong_password(fehlversuche, sekunden):
    assert wait_seconds(fehlversuche) == sekunden


@pytest.mark.parametrize(
    ("sekunden", "countdown", "text"),
    [(30, "0:30", "30 Sekunden"), (60, "1:00", "1 Minute"), (300, "5:00", "5 Minuten")],
)
def test_format_wait_and_wait_text_should_show_countdown_and_words(sekunden, countdown, text):
    assert (format_wait(sekunden), wait_text(sekunden)) == (countdown, text)
