"""NetworkDialog and its window wiring (offscreen Qt). `NetworkReader` itself
is exercised end-to-end in tests/test_net_reader.py; this file covers the
dialog's own validation and how `listen_network()` wires a real reader into a
tab (using a real ephemeral-port listener — no external network needed).
"""

from __future__ import annotations

import socket

import pytest
from PySide6.QtCore import QEventLoop, QObject, QTimer, Signal
from PySide6.QtWidgets import QDialog, QDialogButtonBox


def _wait_for(qapp, predicate, timeout_ms=6000):
    loop = QEventLoop()
    elapsed = {"ms": 0}

    def tick():
        elapsed["ms"] += 50
        if predicate() or elapsed["ms"] >= timeout_ms:
            loop.quit()

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(50)
    loop.exec()
    timer.stop()
    return predicate()


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    return MainWindow()


# --- NetworkDialog (pure view) -----------------------------------------------


def test_dialog_defaults_to_loopback(qapp):
    from zlog.ui.network_dialog import NetworkDialog

    dlg = NetworkDialog()
    assert dlg.get_values() == ("127.0.0.1", 0)


def test_dialog_prefills_last_port(qapp):
    from zlog.ui.network_dialog import NetworkDialog

    dlg = NetworkDialog(last_port=5005)
    assert dlg.get_values() == ("127.0.0.1", 5005)


def test_dialog_remote_checkbox_binds_all_interfaces(qapp):
    from zlog.ui.network_dialog import NetworkDialog

    dlg = NetworkDialog()
    dlg.remote_check.setChecked(True)
    assert dlg.get_values()[0] == "0.0.0.0"


def test_dialog_rejects_invalid_port(qapp):
    from zlog.ui.network_dialog import NetworkDialog

    dlg = NetworkDialog()
    dlg.port_edit.setText("not-a-number")
    ok = dlg.buttons.button(QDialogButtonBox.Ok)
    ok.click()
    assert dlg.result() != QDialog.Accepted  # rejected, dialog stays open

    dlg.port_edit.setText("99999")  # out of range
    ok.click()
    assert dlg.result() != QDialog.Accepted


# --- window wiring -----------------------------------------------------------


def test_listen_network_starts_a_reader_and_resolves_port(qapp, window, monkeypatch):
    import zlog.ui.network_dialog as nd

    class FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.Accepted

        def get_values(self):
            return ("127.0.0.1", 0)

    monkeypatch.setattr(nd, "NetworkDialog", FakeDialog)
    window.listen_network()
    try:
        reader = window._active.reader
        assert reader is not None
        assert _wait_for(qapp, lambda: window._active.stream_label != "tcp:127.0.0.1")
        assert window._active.stream_label.startswith("tcp:")
        assert window._active.stream_label != "tcp:0"  # resolved, not the raw request
    finally:
        window.stop()
    assert window._active.reader is None


def test_listen_network_cancelled_starts_nothing(window, monkeypatch):
    import zlog.ui.network_dialog as nd

    class FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.Rejected

    monkeypatch.setattr(nd, "NetworkDialog", FakeDialog)
    window.listen_network()
    assert window._active.reader is None


def test_last_network_port_round_trips_through_settings(window):
    # `window`'s fixture already patches _settings_path (per-instance monkeypatch
    # persists for the whole test), so a second MainWindow() here reads/writes
    # the same settings file without any extra wiring.
    window._last_network_port = 5005
    window._save_settings()

    from zlog.ui.main_window import MainWindow

    w2 = MainWindow()
    try:
        w2._load_and_apply_settings()
        assert w2._last_network_port == 5005
    finally:
        w2.close()


def _listen(window, monkeypatch, port=0):
    import zlog.ui.network_dialog as nd

    class FakeDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.Accepted

        def get_values(self):
            return ("127.0.0.1", port)

    monkeypatch.setattr(nd, "NetworkDialog", FakeDialog)
    shown = []
    window.statusBar().messageChanged.connect(shown.append)
    window.listen_network()
    return window._active, shown


class StubReader(QObject):
    batch_ready = Signal(list)
    error = Signal(str)
    stream_ended = Signal()

    def __init__(self):
        super().__init__()
        self.running = False

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


def _messages(sess):
    return [entry.message for entry in sess.model._rows]


@pytest.mark.parametrize("in_background", [False, True], ids=["active-tab", "background-tab"])
def test_rejected_second_sender_leaves_the_first_streaming(
    qapp, window, monkeypatch, in_background
):
    sess, shown = _listen(window, monkeypatch)
    try:
        assert _wait_for(qapp, lambda: sess.stream_label != "tcp:127.0.0.1")
        port = sess.reader.port
        with socket.create_connection(("127.0.0.1", port), timeout=2) as first:
            first.sendall(b"first line\n")
            assert _wait_for(qapp, lambda: _messages(sess) == ["first line"])
            if in_background:
                window._new_tab()
                assert window._active is not sess
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                assert _wait_for(qapp, lambda: any("Rejected" in m for m in shown))
                assert "Rejected" in window.statusBar().currentMessage()
                assert sess.reader is not None and sess.reader.isRunning()
                first.sendall(b"later line\n")
                assert _wait_for(qapp, lambda: _messages(sess) == ["first line", "later line"])
    finally:
        window.capture.detach(sess)


@pytest.fixture
def busy_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        yield blocker.getsockname()[1]


def test_failed_bind_stops_the_capture_and_says_why(qapp, window, monkeypatch, busy_port):
    sess, shown = _listen(window, monkeypatch, busy_port)
    assert _wait_for(qapp, lambda: any("Could not listen" in m for m in shown))
    assert sess.reader is None
    assert window.stream_btn.streaming is False
    assert "Could not listen" in window.statusBar().currentMessage()


def test_failed_bind_in_the_active_tab_leaves_another_tabs_extra_reader_running(
    qapp, window, monkeypatch, busy_port
):
    other = window._active
    extra = window.capture.attach(other, StubReader(), primary=False)
    window._new_tab()
    failed, shown = _listen(window, monkeypatch, busy_port)
    assert failed is not other
    assert _wait_for(qapp, lambda: any("Could not listen" in m for m in shown))
    assert extra.running
    assert window.capture.has_extras(other)
    assert window._active is failed
    assert failed.reader is None
    assert window.stream_btn.streaming is False
    assert window.pause_btn.isEnabled() is False
    assert window.refresh_btn.isEnabled()
    assert "Could not listen" in window.statusBar().currentMessage()


def test_reader_error_stops_the_capture_and_keeps_the_reason_shown(window):
    reader = window.capture.attach(window._active, StubReader())
    reader.error.emit("the source failed")
    assert not reader.running
    assert window._active.reader is None
    assert window.statusBar().currentMessage() == "the source failed"


def test_failed_bind_in_a_background_tab_leaves_the_active_capture_running(
    qapp, window, monkeypatch, busy_port
):
    active, _ = _listen(window, monkeypatch)
    failed, shown = _listen(window, monkeypatch, busy_port)
    assert failed is not active
    window.tab_bar.setCurrentIndex(window._sessions.index(active))
    try:
        assert window._active is active
        assert _wait_for(qapp, lambda: any("Could not listen" in m for m in shown))
        assert active.reader is not None and active.reader.isRunning()
        assert failed.reader is None
        assert "Could not listen" in window.statusBar().currentMessage()
    finally:
        window.capture.detach(active)
