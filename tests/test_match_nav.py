"""Match count and chevrons inside the query box."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from zlog.core.models import LogEntry


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    window = MainWindow()
    window.model.append_entries(
        [LogEntry("t", "1", "1", "E", "T", message) for message in ("boom", "quiet", "boom")]
    )
    window.resize(1100, 700)
    window.show()
    window.activateWindow()
    qapp.processEvents()
    yield window
    window.close()


def _type(window, text):
    window.query.setText(text)
    window._apply_query()


@pytest.mark.parametrize("query", ["", "level:E"])
def test_hidden_without_free_text(window, query):
    _type(window, "boom")
    _type(window, query)

    assert window.match_nav.isHidden()
    assert window.query.textMargins().right() == 0


def test_shown_with_zero_matches(window):
    window.search.setText("absent")

    assert not window.match_nav.isHidden()
    assert window.match_label.text() == "0 matches"


def test_chevrons_and_f3_step_matches(window):
    window.search.setText("boom")

    window.match_nav.next_btn.click()
    assert window.match_label.text() == "1/2"
    window.match_nav.next_btn.click()
    assert window.match_label.text() == "2/2"
    window.match_nav.previous_btn.click()
    assert window.match_label.text() == "1/2"

    QTest.keyClick(window, Qt.Key_F3)
    assert window.match_label.text() == "2/2"
    QTest.keyClick(window, Qt.Key_F3, Qt.ShiftModifier)
    assert window.match_label.text() == "1/2"


def test_typed_text_stops_before_the_chevrons(window, qapp):
    window.query.setText("boom " * 40)
    window._apply_query()
    window.search.setText("boom")
    window.query.setCursorPosition(len(window.query.text()))
    qapp.processEvents()

    assert window.query.textMargins().right() == window.match_nav.width()
    assert window.query.cursorRect().center().x() < window.match_nav.x()


def test_tab_goes_from_the_query_through_the_chevrons(window, qapp):
    _type(window, "boom")
    window.query.setFocus()
    order = []
    for _ in range(4):
        QTest.keyClick(qapp.focusWidget(), Qt.Key_Tab)
        order.append(qapp.focusWidget())

    nav = window.match_nav
    assert order == [
        nav.previous_btn,
        nav.next_btn,
        window.save_update_btn,
        window.clear_filters_btn,
    ]
