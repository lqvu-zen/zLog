from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit


def use_palette(window, command=""):
    deadline = time.monotonic() + 20
    used = []

    def act():
        dialog = QApplication.activeModalWidget()
        if dialog is None:
            if time.monotonic() < deadline:
                QTimer.singleShot(5, act)
            return
        used.append(dialog.windowTitle())
        box = dialog.findChild(QLineEdit)
        if command:
            QTest.keyClicks(box, command)
            QTest.keyClick(box, "\r")
        dialog.reject()

    QTimer.singleShot(0, act)
    window._open_command_palette()
    assert used == ["Command Palette"]


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "settings.json")
    return MainWindow()


def test_the_palette_runs_a_menu_command(window):
    window.query.setText("crash")
    use_palette(window, "Clear Filters")

    assert window.query.text() == ""


def test_a_preset_saved_after_the_palette_is_listed_in_it(window, monkeypatch):
    use_palette(window)
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("Mine", True))
    window.query.setText("level:E")
    window.save_current_preset()
    window.query.setText("")
    use_palette(window, "Mine")

    assert window.query.text() == "level:E"
