"""BackgroundTask für sich: Ergebnis oder Fehlertext kommen als Signal zurück (B-013)."""

import threading

from PyQt6.QtCore import QThreadPool
from PyQt6.QtWidgets import QApplication, QPushButton

from mainwindow.background import BackgroundTask


def ignore(_result):
    return None


def collect(task):
    seen = {"finished": [], "failed": []}
    task.signals.finished.connect(lambda done, result: seen["finished"].append((done, result)))
    task.signals.failed.connect(lambda done, message: seen["failed"].append((done, message)))
    return seen


def fail_with(error):
    def work():
        raise error

    return work


def test_run_reports_the_result(app):
    task = BackgroundTask(lambda: {"USD": 1.5}, ignore, None)
    seen = collect(task)

    task.run()

    assert seen == {"finished": [(task, {"USD": 1.5})], "failed": []}


def test_none_is_a_result_and_not_an_error(app):
    task = BackgroundTask(lambda: None, ignore, None)
    seen = collect(task)

    task.run()

    assert seen == {"finished": [(task, None)], "failed": []}


def test_run_reports_the_error_text_instead_of_raising(app):
    task = BackgroundTask(fail_with(OSError("offline")), ignore, None)
    seen = collect(task)

    task.run()

    assert seen == {"finished": [], "failed": [(task, "offline")]}


def test_every_exception_type_ends_as_failed_signal(app):
    for error in (ValueError("kaputt"), KeyError("USD"), RuntimeError("weg")):
        task = BackgroundTask(fail_with(error), ignore, None)
        seen = collect(task)

        task.run()

        assert seen == {"finished": [], "failed": [(task, str(error))]}


def test_run_neither_calls_on_finished_nor_touches_the_button(app):
    button = QPushButton()
    button.setEnabled(False)
    received = []
    task = BackgroundTask(lambda: 7, received.append, button)

    task.run()

    assert received == []
    assert button.isEnabled() is False
    assert task.button is button


def test_pool_does_not_delete_the_task(app):
    task = BackgroundTask(lambda: 1, ignore, None)

    assert task.autoDelete() is False


def test_work_runs_in_pool_and_signal_arrives_in_gui_thread(app):
    gui_thread = threading.get_ident()
    seen = []
    task = BackgroundTask(threading.get_ident, ignore, None)
    task.signals.finished.connect(
        lambda _done, worker: seen.append((worker, threading.get_ident()))
    )

    QThreadPool.globalInstance().start(task)
    QThreadPool.globalInstance().waitForDone()
    QApplication.processEvents()

    assert len(seen) == 1
    worker_thread, receiving_thread = seen[0]
    assert worker_thread != gui_thread
    assert receiving_thread == gui_thread


def test_error_in_pool_arrives_in_gui_thread(app):
    gui_thread = threading.get_ident()
    seen = []
    task = BackgroundTask(fail_with(OSError("offline")), ignore, None)
    task.signals.failed.connect(
        lambda _done, message: seen.append((message, threading.get_ident()))
    )

    QThreadPool.globalInstance().start(task)
    QThreadPool.globalInstance().waitForDone()
    QApplication.processEvents()

    assert seen == [("offline", gui_thread)]
