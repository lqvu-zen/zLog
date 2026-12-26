"""The header: one Start/Stop button, quiet controls around it."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QPushButton, QStyle, QWidget

from zlog.adb.devices import Device
from zlog.ui.theme import THEMES, build_stylesheet


class _StubReader(QObject):
    batch_ready = Signal(list)
    error = Signal(str)
    stream_ended = Signal()

    def __init__(self, *_args, serial=None, **_kwargs):
        super().__init__()
        self.serial = serial

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def isRunning(self) -> bool:
        return True


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    import zlog.ui.main_window as mw

    monkeypatch.setattr(mw.MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(mw.MainWindow, "_refresh_process_map", lambda self: None)
    monkeypatch.setattr(mw, "AdbReader", _StubReader)
    monkeypatch.setattr(mw, "is_supported", lambda: False)
    window = mw.MainWindow()
    window._populate_devices([Device("emulator-5554", "device")])
    yield window
    window.stop()


def test_stream_button_starts_then_stops_a_capture(window):
    assert window.stream_btn.text() == "Start"

    window.stream_btn.click()
    assert window.stream_btn.text() == "Stop"
    assert window.reader is not None

    window.stream_btn.click()
    assert window.stream_btn.text() == "Start"
    assert window.reader is None


def test_stream_button_is_disabled_with_nothing_to_stream(window):
    window._populate_devices([])

    assert window.stream_btn.text() == "Start"
    assert not window.stream_btn.isEnabled()


def test_stream_button_says_stop_for_a_merged_view_after_a_tab_switch(window):
    window._populate_devices([Device("one", "device"), Device("two", "device")])
    window.start_merged()

    window._new_tab()
    assert window.stream_btn.text() == "Start"
    window.tab_bar.setCurrentIndex(0)

    assert window.stream_btn.text() == "Stop"
    assert window.stream_btn.isEnabled()


def test_stream_button_says_stop_while_waiting_to_reconnect(window):
    window.stream_btn.click()
    sess = window._active
    window._on_stream_ended(sess)

    window._new_tab()
    window.tab_bar.setCurrentIndex(0)
    assert window.stream_btn.text() == "Stop"

    window.stream_btn.click()
    assert sess.want_stream is False
    assert window.stream_btn.text() == "Start"


def test_double_clicking_start_does_not_stop_it(window, qapp):
    window.show()
    qapp.processEvents()

    QTest.mouseClick(window.stream_btn, Qt.LeftButton)
    QTest.mouseDClick(window.stream_btn, Qt.LeftButton)
    QTest.mouseRelease(window.stream_btn, Qt.LeftButton)

    assert window.stream_btn.text() == "Stop"


def test_stream_button_keeps_its_width_across_states(window):
    idle = window.stream_btn.sizeHint().width()

    window.stream_btn.click()

    assert window.stream_btn.sizeHint().width() == idle


def _left_edge(button: QPushButton) -> str:
    button.setGeometry(0, 0, 80, 30)
    host = button.parentWidget()
    host.resize(80, 30)
    return host.grab().toImage().pixelColor(0, 15).name()


def test_header_buttons_are_flat_and_dialog_buttons_are_not(qapp):
    theme = THEMES["Light"]
    header = QWidget()
    header.setObjectName("headerBar")
    quiet = QPushButton(header)
    header.setStyleSheet(build_stylesheet(theme))
    dialog = QDialog()
    bordered = QPushButton(dialog)
    bordered.setAutoDefault(False)
    dialog.setStyleSheet(build_stylesheet(theme))

    assert _left_edge(quiet) == theme.window
    assert _left_edge(bordered) == theme.muted


def test_icon_only_buttons_have_accessible_names(window):
    buttons = (
        window.refresh_btn,
        window.clear_btn,
        window.to_top_btn,
        window.to_latest_btn,
        window.load_pkgs_btn,
        window.match_nav.previous_btn,
        window.match_nav.next_btn,
    )
    for button in buttons:
        assert button.text() == ""
        assert button.accessibleName()
        assert not button.icon().isNull()


def test_header_icons_follow_the_theme(window):
    size = window.style().pixelMetric(QStyle.PM_SmallIconSize)

    def ink() -> set[str]:
        image = window.clear_btn.icon().pixmap(size, size).toImage()
        return {
            image.pixelColor(x, y).name()
            for x in range(image.width())
            for y in range(image.height())
            if image.pixelColor(x, y).alpha() == 255
        }

    window.apply_theme("Light")
    assert THEMES["Light"].text in ink()
    window.apply_theme("Dark")
    assert THEMES["Dark"].text in ink()
