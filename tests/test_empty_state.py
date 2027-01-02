"""The log view's empty state: which message each state gets, and that the
offered links reach their flows."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtTest import QTest

from zlog.core.models import LogEntry
from zlog.core.tabtitle import DISCONNECTED, IDLE, PAUSED, STREAMING
from zlog.ui.empty_state import CAPTURE_PC, GET_ADB, OPEN_LOG, empty_message

NO_LOGS = "No logs yet — pick a device and press Start,\nor open a saved log (File → Open)."


class _Reader(QObject):
    batch_ready = Signal(list)
    error = Signal(str)
    stream_ended = Signal()

    def start(self):
        pass

    def stop(self):
        pass

    def isRunning(self):
        return True


@pytest.fixture
def calls():
    return []


@pytest.fixture
def window(qapp, tmp_path, monkeypatch, calls):
    import zlog.ui.main_window as mw

    cls = mw.MainWindow
    monkeypatch.setattr(cls, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(cls, "_get_adb", lambda self: calls.append(GET_ADB))
    monkeypatch.setattr(cls, "capture_debug_output", lambda self: calls.append(CAPTURE_PC))
    monkeypatch.setattr(cls, "open_log", lambda self: calls.append(OPEN_LOG))
    monkeypatch.setattr(mw, "is_supported", lambda: True)
    monkeypatch.setattr(mw, "list_devices", lambda *_a, **_k: [])
    win = cls()
    yield win
    win.hide()


def _lose_adb(window):
    window._on_device_list_failed("adb not found", missing=True, user_initiated=False)


def _offered(window):
    return [a for a, b in window.empty_state.buttons.items() if not b.isHidden()]


def _text(window):
    message = window.empty_state.message()
    return None if message is None else message.text


@pytest.mark.parametrize(
    ("rows", "visible", "state", "missing", "can_capture", "text", "actions"),
    [
        (3, 0, STREAMING, True, True, "No lines match the current filters.", ()),
        (0, 0, STREAMING, True, True, "Capturing. New lines will appear here.", ()),
        (0, 0, PAUSED, False, True, "Capturing. New lines will appear here.", ()),
        (
            0,
            0,
            DISCONNECTED,
            True,
            True,
            "Device disconnected. Waiting for it to come back.",
            (),
        ),
        (0, 0, IDLE, True, True, "adb not found.", (GET_ADB, CAPTURE_PC, OPEN_LOG)),
        (0, 0, IDLE, True, False, "adb not found.", (GET_ADB, OPEN_LOG)),
        (0, 0, IDLE, False, True, NO_LOGS, ()),
    ],
)
def test_each_state_gets_its_message(rows, visible, state, missing, can_capture, text, actions):
    message = empty_message(rows, visible, state, missing, can_capture)

    assert (message.text, message.actions) == (text, actions)


def test_visible_rows_hide_the_message():
    assert empty_message(3, 1, IDLE, True, True) is None


@pytest.mark.parametrize(
    ("state", "text"),
    [(IDLE, NO_LOGS), (DISCONNECTED, "Device disconnected. Waiting for it to come back.")],
)
def test_a_listed_iphone_hides_that_adb_is_missing(state, text):
    message = empty_message(0, 0, state, True, True, has_iphone=True)

    assert (message.text, message.actions) == (text, ())


def test_each_link_calls_its_flow(window, calls):
    _lose_adb(window)

    assert _offered(window) == [GET_ADB, CAPTURE_PC, OPEN_LOG]
    for button in window.empty_state.buttons.values():
        button.click()

    assert calls == [GET_ADB, CAPTURE_PC, OPEN_LOG]


def test_status_bar_link_gets_adb(window, calls):
    _lose_adb(window)

    window.adb_status.click()

    assert calls == [GET_ADB]


def test_no_capture_link_where_this_pc_is_unsupported(window, monkeypatch):
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "is_supported", lambda: False)
    _lose_adb(window)

    assert _offered(window) == [GET_ADB, OPEN_LOG]


def test_rows_hide_the_message_and_filtering_them_all_brings_one_back(window):
    window.model.append_entries([LogEntry("t", "1", "1", "I", "T", "hello")])
    assert window.empty_state.isHidden()

    window.search.setText("nothing matches this")

    assert not window.empty_state.isHidden()
    assert _text(window) == "No lines match the current filters."


def test_message_follows_the_capture_state(window):
    _lose_adb(window)
    sess = window._active

    window.capture.attach(sess, _Reader(), stream_label="stub")
    window._set_streaming_controls()
    assert _text(window) == "Capturing. New lines will appear here."

    sess.want_stream = True
    window._on_stream_ended(sess)
    assert _text(window) == "Device disconnected. Waiting for it to come back."

    window.stop()
    assert _text(window) == "adb not found."


def test_starting_a_device_stream_updates_the_message(window, monkeypatch):
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw, "AdbReader", lambda **_kwargs: _Reader())

    window._start_reader("SER1")

    assert _text(window) == "Capturing. New lines will appear here."
    window.stop()


def _start_merge(window, monkeypatch):
    import zlog.ui.main_window as mw
    from zlog.core.devices import Device

    monkeypatch.setattr(mw, "AdbReader", lambda **_kwargs: _Reader())
    window._populate_devices([Device("SER1", "device"), Device("SER2", "device")])
    window.start_merged()
    assert len(window.capture.extra_readers) == 2


def test_a_merged_capture_says_it_is_capturing_until_it_stops(window, monkeypatch):
    _start_merge(window, monkeypatch)
    assert _text(window) == "Capturing. New lines will appear here."

    window.stream_btn.click()
    assert _text(window) == NO_LOGS


def test_a_merged_capture_that_fails_stops_saying_it_is_capturing(window, monkeypatch):
    _start_merge(window, monkeypatch)
    window.capture.extra_readers[0].error.emit("adb died")
    assert _text(window) == NO_LOGS


def test_a_merged_capture_does_not_claim_another_tab(window, monkeypatch):
    _start_merge(window, monkeypatch)
    window._new_tab()
    assert _text(window) == NO_LOGS

    window.tab_bar.setCurrentIndex(0)
    assert _text(window) == "Capturing. New lines will appear here."
    window.stop()


def test_tab_reaches_the_links(window, qapp):
    _lose_adb(window)
    window.show()
    window.activateWindow()
    window.table.setFocus()
    qapp.processEvents()

    reached = []
    for _ in range(3):
        QTest.keyClick(qapp.focusWidget(), Qt.Key_Tab)
        reached.append(qapp.focusWidget())

    assert reached == list(window.empty_state.buttons.values())


def test_message_still_fills_the_view_after_scrolled_rows_are_cleared(window, qapp):
    window.show()
    window.model.append_entries([LogEntry("t", "1", "1", "I", "T", str(i)) for i in range(500)])
    qapp.processEvents()
    window.table.scrollToBottom()
    qapp.processEvents()

    window.model.clear()
    qapp.processEvents()

    assert window.empty_state.geometry() == window.table.viewport().rect()


def test_message_keeps_the_app_font_rather_than_the_log_font(window, qapp):
    _lose_adb(window)
    window.show()
    window._set_font_delta(8)
    window.apply_theme("Dark")
    qapp.processEvents()

    assert window.empty_state.label.font().family() == qapp.font().family()
    assert window.empty_state.label.font().pointSize() == qapp.font().pointSize()
