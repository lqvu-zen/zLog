"""Each test starts with no window, key or widget left over from the one before."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

TWO_TESTS = """
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTableWidget, QWidget


def test_leaves_things_behind(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    window = MainWindow()
    window.show()
    dialog = QWidget()
    dialog.itself = dialog
    QTest.keyClick(window, Qt.Key_F3, Qt.ShiftModifier)


def test_no_widget_is_left(qapp):
    assert [type(w).__name__ for w in QApplication.topLevelWidgets()] == []


def test_no_key_is_held(qapp):
    table = QTableWidget(3, 1)
    table.setSelectionBehavior(QTableWidget.SelectRows)
    table.selectRow(1)
    assert [index.row() for index in table.selectionModel().selectedRows()] == [1]


def test_that_fails(qapp):
    raise AssertionError("shown in the summary")
"""


def _run(tmp_path, *names):
    path = tmp_path / "test_two.py"
    path.write_text(TWO_TESTS, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).parent)}
    command = [sys.executable, "-m", "pytest", "-p", "no:randomly", "-p", "conftest"]
    return subprocess.run(
        [*command, *(f"{path}::{name}" for name in names)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        cwd=tmp_path,
        timeout=120,
    )


def test_windows_and_dropped_widgets_are_gone_before_the_next_test(tmp_path):
    result = _run(tmp_path, "test_leaves_things_behind", "test_no_widget_is_left")
    assert result.returncode == 0, result.stdout


def test_a_held_modifier_is_released_before_the_next_test(tmp_path):
    result = _run(tmp_path, "test_leaves_things_behind", "test_no_key_is_held")
    assert result.returncode == 0, result.stdout


def test_a_failure_is_explained_before_the_process_exits(tmp_path):
    result = _run(tmp_path, "test_that_fails")
    assert result.returncode == 1
    assert "shown in the summary" in result.stdout
