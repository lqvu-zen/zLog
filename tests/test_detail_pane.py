"""The detail pane stays a slim header until there is a line to show."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from zlog.core.models import LogEntry


@pytest.fixture
def open_window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    path = tmp_path / "settings.json"
    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: path)
    opened = []

    def make(**settings):
        if settings:
            path.write_text(json.dumps(settings), encoding="utf-8")
        window = MainWindow()
        window.resize(1100, 700)
        opened.append(window)
        return window

    yield make
    for window in opened:
        window.hide()


def _batch(window, n):
    window.on_batch(
        [LogEntry(f"06-30 12:00:{i % 60:02d}.000", "1", "2", "I", "T", f"l{i}") for i in range(n)]
    )


def _shown(open_window, qapp, rows=20, **settings):
    window = open_window(**settings)
    window.show()
    _batch(window, rows)
    QTest.qWait(200)
    return window


def _expanded(window):
    pane = window.detail_pane
    assert pane.header.isHidden() is pane.is_expanded()
    assert window.detail.isHidden() is not pane.is_expanded()
    return pane.is_expanded()


def _click_row(window, row):
    pos = window.table.visualRect(window.proxy.index(row, 0)).center()
    QTest.mouseClick(window.table.viewport(), Qt.LeftButton, Qt.NoModifier, pos)


def _tailing(window):
    sb = window.table.verticalScrollBar()
    return sb.maximum() > 0 and sb.value() >= sb.maximum() - 4


def test_fresh_window_gives_the_log_the_height(open_window, qapp):
    window = _shown(open_window, qapp)
    assert not _expanded(window)
    assert window.detail_pane.height() == window.detail_pane.header.sizeHint().height()
    assert window.detail_pane.state() == ""


def test_clicking_a_line_expands_and_shows_it(open_window, qapp):
    window = _shown(open_window, qapp)
    _click_row(window, 3)
    qapp.processEvents()
    assert _expanded(window)
    assert "l3" in window.detail.toPlainText()
    assert abs(window.detail_pane.height() - 150) <= 2


def test_enter_expands(open_window, qapp):
    window = _shown(open_window, qapp)
    window.table.selectionModel().setCurrentIndex(
        window.proxy.index(2, 0), window.table.selectionModel().SelectionFlag.NoUpdate
    )
    assert not _expanded(window)
    QTest.keyClick(window.table, Qt.Key_Return)
    assert _expanded(window)


def test_header_click_expands(open_window, qapp):
    window = _shown(open_window, qapp)
    QTest.mouseClick(window.detail_pane.header, Qt.LeftButton)
    assert _expanded(window)


def test_tabbing_into_the_log_does_not_expand(open_window, qapp):
    window = _shown(open_window, qapp)
    window.activateWindow()
    window.table.setFocus(Qt.TabFocusReason)
    qapp.processEvents()
    assert window.table.currentIndex().isValid()
    assert not _expanded(window)


def test_clicked_line_near_the_tail_stays_visible_and_selected(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    assert _tailing(window)
    row = window.proxy.rowCount() - 1
    _click_row(window, row)
    QTest.qWait(150)
    assert _expanded(window)
    assert window.table.selectionModel().isSelected(window.proxy.index(row, 0))
    rect = window.table.visualRect(window.proxy.index(row, 0))
    assert window.table.viewport().rect().contains(rect.center())
    sb = window.table.verticalScrollBar()
    stuck_at = sb.value()
    _batch(window, 50)
    QTest.qWait(150)
    assert sb.value() == stuck_at


def test_moving_off_a_stale_current_row_keeps_the_new_selection(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    model = window.table.selectionModel()
    model.setCurrentIndex(window.proxy.index(0, 0), model.SelectionFlag.NoUpdate)
    window.table.scrollToBottom()
    qapp.processEvents()
    last = window.proxy.index(window.proxy.rowCount() - 1, 0)
    flags = model.SelectionFlag.ClearAndSelect | model.SelectionFlag.Rows
    model.setCurrentIndex(last, flags)
    qapp.processEvents()
    assert _expanded(window)
    assert model.isSelected(last)
    assert window.table.viewport().rect().contains(window.table.visualRect(last).center())


def test_header_click_while_tailing_keeps_following(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    assert _tailing(window)
    QTest.mouseClick(window.detail_pane.header, Qt.LeftButton)
    QTest.qWait(150)
    assert _expanded(window)
    assert _tailing(window)
    _batch(window, 50)
    QTest.qWait(200)
    assert _tailing(window)


def test_selecting_again_does_not_move_the_view_or_the_divider(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    window.table.selectRow(399)
    window._splitter.moveSplitter(300, 1)
    qapp.processEvents()
    sizes = window._splitter.sizes()
    window.table.verticalScrollBar().setValue(0)
    window.table.selectAll()
    qapp.processEvents()
    assert window.table.verticalScrollBar().value() == 0
    assert window._splitter.sizes() == sizes


def test_an_automatic_height_is_not_saved_but_a_dragged_one_is(open_window, qapp):
    first = _shown(open_window, qapp)
    first.table.selectRow(1)
    assert _expanded(first)
    first._save_settings()
    assert not _expanded(open_window())

    first._splitter.moveSplitter(250, 1)
    qapp.processEvents()
    dragged = first._splitter.sizes()
    first._save_settings()
    second = open_window()
    assert _expanded(second)
    second.show()
    qapp.processEvents()
    assert abs(second._splitter.sizes()[1] - dragged[1]) <= 4
    assert second.detail_pane.state() != ""


@pytest.mark.parametrize("junk", ["garbage", "Z2FyYmFnZQ==", "\u2026", 5, None])
def test_unreadable_saved_state_stays_collapsed(open_window, qapp, junk):
    window = open_window(splitter_state=junk)
    assert not _expanded(window)
    assert window.detail_pane.state() == ""


def test_show_details_off_then_on_with_a_selected_line_expands(open_window, qapp):
    window = _shown(open_window, qapp, show_details=False)
    assert window.detail_pane.isHidden()
    window.table.selectRow(1)
    assert not _expanded(window)
    window.details_action.setChecked(True)
    assert not window.detail_pane.isHidden()
    assert _expanded(window)


def test_show_details_on_without_a_selection_shows_only_the_header(open_window, qapp):
    window = _shown(open_window, qapp)
    window.details_action.setChecked(False)
    assert window.detail_pane.isHidden()
    window.details_action.setChecked(True)
    assert not window.detail_pane.isHidden()
    assert not _expanded(window)


def test_header_height_tracks_a_theme_change(open_window, qapp):
    window = _shown(open_window, qapp)
    window.apply_theme("Dark")
    qapp.processEvents()
    assert window.detail_pane.height() == window.detail_pane.header.sizeHint().height()


def _drag_to(window, qapp, pos):
    viewport = window.table.viewport()
    move = QMouseEvent(
        QEvent.MouseMove,
        QPointF(pos),
        QPointF(viewport.mapToGlobal(pos)),
        Qt.NoButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    qapp.sendEvent(viewport, move)


def _press_row(window, row):
    pos = window.table.visualRect(window.proxy.index(row, 0)).center()
    QTest.mousePress(window.table.viewport(), Qt.LeftButton, Qt.NoModifier, pos)
    return pos


def _selected_rows(window):
    return sorted(index.row() for index in window.table.selectionModel().selectedRows())


def _is_visible(window, row):
    rect = window.table.visualRect(window.proxy.index(row, 0))
    return window.table.viewport().rect().contains(rect.center())


@pytest.mark.parametrize("row", [394, 395, 396, 397, 398, 399])
def test_a_shaky_click_near_the_bottom_selects_only_that_line(open_window, qapp, row):
    window = _shown(open_window, qapp, rows=400)
    pos = _press_row(window, row)
    shaken = pos + QPoint(1, 0)
    _drag_to(window, qapp, shaken)
    assert window.table.indexAt(shaken).row() == row
    QTest.qWait(150)
    QTest.mouseRelease(window.table.viewport(), Qt.LeftButton, Qt.NoModifier, shaken)
    QTest.qWait(150)
    assert _selected_rows(window) == [row]
    assert _expanded(window)
    assert _is_visible(window, row)

    value = window.table.verticalScrollBar().value()
    _batch(window, 50)
    QTest.qWait(150)
    assert window.table.verticalScrollBar().value() == value
    assert _selected_rows(window) == [row]


def test_the_pane_waits_for_the_release(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    pos = _press_row(window, 396)
    QTest.qWait(50)
    assert not _expanded(window)
    QTest.mouseRelease(window.table.viewport(), Qt.LeftButton, Qt.NoModifier, pos)
    qapp.processEvents()
    assert _expanded(window)


def test_releasing_outside_the_log_still_expands(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    _press_row(window, 396)
    outside = QPoint(-40, window.table.viewport().height() + 60)
    QTest.mouseRelease(window.table.viewport(), Qt.LeftButton, Qt.NoModifier, outside)
    QTest.qWait(150)
    assert _expanded(window)
    assert _selected_rows(window) == [396]
    assert _is_visible(window, 396)


@pytest.mark.parametrize("kind", [QEvent.WindowDeactivate, QEvent.Hide])
def test_a_release_that_never_arrives_does_not_leave_the_pane_waiting(open_window, qapp, kind):
    window = _shown(open_window, qapp, rows=400)
    _press_row(window, 396)
    qapp.sendEvent(window.table.viewport(), QEvent(kind))
    qapp.processEvents()
    assert _expanded(window)


def test_selecting_from_the_keyboard_expands_at_once(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    window.table.setCurrentIndex(window.proxy.index(390, 0))
    window.table.clearSelection()
    assert _expanded(window)
    window.detail_pane.collapse()
    QTest.keyClick(window.table, Qt.Key_Down)
    assert _expanded(window)
    assert _selected_rows(window) == [391]


def test_scrolling_back_to_the_tail_after_a_click_resumes_following(open_window, qapp):
    window = _shown(open_window, qapp, rows=400)
    _click_row(window, 396)
    QTest.qWait(150)
    _batch(window, 50)
    QTest.qWait(150)
    sb = window.table.verticalScrollBar()
    sb.setValue(sb.maximum())
    qapp.processEvents()
    assert _selected_rows(window) == []
    _batch(window, 50)
    QTest.qWait(200)
    assert _tailing(window)


TRACE = ["java.lang.RuntimeException: x", "    at a.b.C.d(C.java:1)", "    at a.b.C.e(C.java:2)"]


def _with_trace(open_window, lines_after):
    window = open_window()
    window.show()
    _batch(window, 400)
    window.on_batch(
        [LogEntry("06-30 12:01:00.000", "1", "2", "E", "AndroidRuntime", text) for text in TRACE]
    )
    _batch(window, lines_after)
    QTest.qWait(250)
    return window


def _second_click(window, qapp, pos):
    under = window.childAt(pos)
    local = under.mapFrom(window, pos)
    for kind, held in (
        (QEvent.MouseButtonDblClick, Qt.LeftButton),
        (QEvent.MouseButtonRelease, Qt.NoButton),
    ):
        event = QMouseEvent(
            kind,
            QPointF(local),
            QPointF(under.mapToGlobal(local)),
            Qt.LeftButton,
            held,
            Qt.NoModifier,
        )
        qapp.sendEvent(under, event)


def _row_pos_in_window(window, row):
    pos = window.table.visualRect(window.proxy.index(row, 0)).center()
    return window.table.viewport().mapTo(window, pos)


def _after_double_click_time():
    QTest.qWait(QApplication.doubleClickInterval() + 100)


def _visible_messages(window):
    entries = [window.proxy.index(r, 0).data(Qt.UserRole) for r in range(window.proxy.rowCount())]
    return [entry.message for entry in entries]


def _expected_messages(window, folded):
    messages = [entry.message for entry in window.model.all_entries()]
    return [text for text in messages if not (folded and text in TRACE[1:])]


@pytest.mark.parametrize("lines_after", [0, 2, 4, 15, 400])
def test_double_clicking_a_fold_header_folds_it_anywhere_in_the_log(open_window, qapp, lines_after):
    window = _with_trace(open_window, lines_after)
    for folded in (True, False, True, False):
        window.table.scrollTo(window.proxy.index(400, 0))
        pos = _row_pos_in_window(window, 400)
        _click_row(window, 400)
        QTest.qWait(50)
        _second_click(window, qapp, pos)
        assert _visible_messages(window) == _expected_messages(window, folded)
        _batch(window, 3)
        QTest.qWait(150)
        assert _visible_messages(window) == _expected_messages(window, folded)
    _after_double_click_time()
    assert not _expanded(window)


def test_folding_away_from_the_tail_keeps_the_header_selected(open_window, qapp):
    window = _with_trace(open_window, 400)
    window.table.scrollTo(window.proxy.index(400, 0))
    pos = _row_pos_in_window(window, 400)
    _click_row(window, 400)
    _second_click(window, qapp, pos)
    assert window.model.is_folded(400)
    assert _selected_rows(window) == [400]

    QTest.mouseClick(window.detail_pane.header, Qt.LeftButton)
    assert _expanded(window)
    assert TRACE[0] in window.detail.toPlainText()


@pytest.mark.parametrize("selected", [0, 2])
@pytest.mark.parametrize("lines_after", [4, 400])
def test_folding_every_trace_from_the_menu_with_a_line_selected(
    open_window, qapp, lines_after, selected
):
    window = _with_trace(open_window, lines_after)
    for folded in (True, False, True, False):
        window.table.selectRow(400 + selected if folded else 400)
        window.fold_action.trigger()
        assert window.fold_action.isChecked() is folded
        assert _visible_messages(window) == _expected_messages(window, folded)
        _batch(window, 3)
        QTest.qWait(150)
        assert _visible_messages(window) == _expected_messages(window, folded)


def test_one_click_on_a_fold_header_expands_once_a_double_click_is_ruled_out(open_window, qapp):
    window = _with_trace(open_window, 0)
    _click_row(window, 400)
    QTest.qWait(50)
    assert not _expanded(window)
    _after_double_click_time()
    assert _expanded(window)
    assert _is_visible(window, 400)
    assert _selected_rows(window) == [400]


def test_a_fold_header_selected_from_the_keyboard_expands_at_once(open_window, qapp):
    window = _with_trace(open_window, 0)
    model = window.table.selectionModel()
    model.setCurrentIndex(window.proxy.index(399, 0), model.SelectionFlag.NoUpdate)
    QTest.keyClick(window.table, Qt.Key_Down)
    assert _selected_rows(window) == [400]
    assert _expanded(window)


def test_enter_after_clicking_a_fold_header_expands_at_once(open_window, qapp):
    window = _with_trace(open_window, 0)
    _click_row(window, 400)
    QTest.keyClick(window.table, Qt.Key_Return)
    assert _expanded(window)


def test_a_plain_line_clicked_after_a_fold_header_expands_on_its_own_release(open_window, qapp):
    window = _with_trace(open_window, 4)
    _click_row(window, 400)
    _click_row(window, 390)
    qapp.processEvents()
    assert _expanded(window)
    assert _selected_rows(window) == [390]


def _clear_the_selection(window):
    window.table.clearSelection()


def _switch_to_another_tab(window):
    window._new_tab()


def _hide_the_details(window):
    window.details_action.setChecked(False)


def _clear_the_log(window):
    window.model.clear()


@pytest.mark.parametrize(
    "meanwhile",
    [_clear_the_selection, _switch_to_another_tab, _hide_the_details, _clear_the_log],
)
def test_a_waiting_fold_header_click_does_not_expand_late(open_window, qapp, meanwhile):
    window = _with_trace(open_window, 0)
    _click_row(window, 400)
    meanwhile(window)
    _after_double_click_time()
    assert not _expanded(window)
