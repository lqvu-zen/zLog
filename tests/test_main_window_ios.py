from __future__ import annotations

import json
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from zlog.core.devices import LOCAL_DBWIN, Device
from zlog.core.models import LogEntry
from zlog.core.proguard import parse_mapping

PYTHON = getattr(sys, "_base_executable", None) or sys.executable
UDID = "00008120-00AA11BB22CC"
SERIAL = f"ios:{UDID}"
TIMEOUT = 20
NO_LOGS = "No logs yet — pick a device and press Start,\nor open a saved log (File → Open)."


def phone(state="device", name="Lan", serial=SERIAL):
    return Device(serial, state, name)


class FakeReader(QObject):
    batch_ready = Signal(list)
    error = Signal(str)
    stream_ended = Signal()
    process_names = Signal(dict)

    def __init__(self, serial, tool_dir, parent=None):
        super().__init__(parent)
        self.serial = serial
        self.tool_dir = tool_dir
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def isRunning(self):
        return self.started and not self.stopped


class FakeAdbReader(FakeReader):
    def __init__(self, serial=None, **_options):
        super().__init__(serial, "")


class GoIos:
    def __init__(self):
        self.phones = []
        self.error = None
        self.hold = False
        self.calls = []
        self.running = 0
        self.most_running = 0

    def list(self, folder, stop):
        self.calls.append(folder)
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        try:
            answer, error = list(self.phones), self.error
            while self.hold:
                if stop.is_set():
                    raise InterruptedError("cancelled")
                time.sleep(0.01)
            if error:
                raise error
            return answer
        finally:
            self.running -= 1


def spin(condition) -> None:
    deadline = time.monotonic() + TIMEOUT
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        loop = QEventLoop()
        QTimer.singleShot(5, loop.quit)
        loop.exec()


@pytest.fixture
def bench(qapp, tmp_path, monkeypatch):
    import zlog.ui.main_window as mw
    from zlog.ui import adb_setup_flow, ios_devices

    app_data = tmp_path / "app"
    tool = app_data / "go-ios" / "ios.exe"
    tool.parent.mkdir(parents=True)
    tool.write_bytes(b"not a program")
    settings = tmp_path / "settings.json"
    go_ios = GoIos()
    readers = []
    windows = []
    box = SimpleNamespace(
        go_ios=go_ios,
        tool=tool,
        settings=settings,
        readers=readers,
        android=[Device("AAA", "device")],
        mw=mw,
        ios_devices=ios_devices,
    )

    def list_devices(*_args, **_kwargs):
        if isinstance(box.android, Exception):
            raise box.android
        return list(box.android)

    def reader(serial, tool_dir):
        readers.append(FakeReader(serial, tool_dir))
        return readers[-1]

    monkeypatch.setattr(mw.MainWindow, "_settings_path", lambda self: settings)
    monkeypatch.setattr(mw.MainWindow, "_adb_data_dir", lambda self: str(app_data))
    monkeypatch.setattr(mw, "is_supported", lambda: True)
    monkeypatch.setattr(mw, "list_devices", list_devices)
    monkeypatch.setattr(mw, "AdbReader", FakeAdbReader)
    monkeypatch.setattr(adb_setup_flow, "ask_adb_setup", lambda _parent: "later")
    monkeypatch.setattr(ios_devices, "ios_supported", lambda _name: True)
    monkeypatch.setattr(ios_devices, "list_ios_devices", go_ios.list)
    monkeypatch.setattr(ios_devices, "IosLogReader", reader)

    def launch(*phones, settle=True):
        if phones:
            go_ios.phones = list(phones)
        window = mw.MainWindow()
        windows.append(window)
        if settle:
            spin(lambda: not window.iphones.busy)
        return window

    box.launch = launch
    yield box
    go_ios.hold = False
    for window in windows:
        window.close()


def items(window):
    return [window.device_box.itemText(i) for i in range(window.device_box.count())]


def status(window):
    return window.statusBar().currentMessage()


def refresh(window):
    window.refresh_btn.click()
    spin(lambda: not window.iphones.busy)


def pick(window, serial):
    window.device_box.setCurrentIndex(window.device_box.findData(serial))
    window.device_box.activated.emit(window.device_box.currentIndex())


def stream(window):
    pick(window, SERIAL)
    window.stream_btn.click()
    return window._active


def drop(bench, window):
    bench.go_ios.phones = []
    bench.readers[-1].stream_ended.emit()
    spin(lambda: not window.iphones.busy)


def adb_actions(window):
    return [
        window.clear_device_btn,
        window.clear_buffer_act,
        window.connect_btn,
        window.dumpsys_act,
        window.device_files_act,
    ]


def test_iphones_are_listed_between_android_and_this_pc(bench):
    window = bench.launch(phone(), phone("unauthorized", "", "ios:00-BB"))

    assert items(window) == [
        "AAA",
        "Lan (iPhone)",
        "iPhone (tap Trust on the iPhone)",
        "This PC (debug output)",
    ]
    assert bench.go_ios.calls == [str(bench.tool.parent)]
    assert status(window) == "3 device(s) found. Tap Trust on the iPhone, then press Refresh."


def test_an_untrusted_iphone_cannot_be_started(bench):
    window = bench.launch(phone("unauthorized", ""))
    window.device_box.setCurrentIndex(1)

    assert window.device_box.currentText() == "iPhone (tap Trust on the iPhone)"
    assert not window.stream_btn.isEnabled()
    assert not window.crash_reports_act.isEnabled()
    assert [act.isEnabled() for act in adb_actions(window)] == [False] * 5


def test_start_streams_the_iphone_into_the_active_tab(bench):
    window = bench.launch(phone())
    window.model.merge_process_names({"7": "old.app"})
    window.model.append_entries([LogEntry("t", "7", "7", "I", "T", "android")])
    stream(window)
    reader = bench.readers[0]

    assert (reader.serial, reader.tool_dir, reader.started) == (
        SERIAL,
        str(bench.tool.parent),
        True,
    )
    assert status(window) == "Streaming the log of Lan…"
    assert window.stream_btn.text() == "Stop"
    assert window.model.process_name("7") == ""
    assert window.tab_bar.tabText(0) == "● Lan (1)"
    assert not window.device_box.isEnabled() and not window.refresh_btn.isEnabled()

    reader.batch_ready.emit([LogEntry("t", "1", "1", "I", "T", "iphone")])
    assert [e.message for e in window.model.all_entries()] == ["android", "iphone"]

    window.stream_btn.click()
    assert reader.stopped
    assert window.tab_bar.tabText(0) == "Lan (2)"
    assert SERIAL not in window.tab_bar.tabToolTip(0)
    assert status(window) == "Stopped."


def test_clear_on_start_empties_the_tab_for_an_iphone(bench):
    window = bench.launch(phone())
    window.model.append_entries([LogEntry("t", "7", "7", "I", "T", "android")])
    window.clear_on_start_action.setChecked(True)
    stream(window)

    assert window.model.rowCount() == 0


def test_an_android_start_forgets_the_iphones_process_names(bench):
    window = bench.launch(phone())
    stream(window)
    bench.readers[0].process_names.emit({"7": "SpringBoard"})
    window.stream_btn.click()
    pick(window, "AAA")
    window.stream_btn.click()

    assert window.model.process_name("7") == ""
    window.model.merge_process_names({"7": "com.android.app"})
    window.stream_btn.click()
    window.stream_btn.click()
    assert window.model.process_name("7") == "com.android.app"


def test_proc_and_the_app_box_narrow_an_iphone_log(bench):
    window = bench.launch(phone())
    stream(window)
    reader = bench.readers[0]
    reader.process_names.emit({"7": "SpringBoard", "8": "backboardd"})
    reader.batch_ready.emit(
        [LogEntry("t", "7", "1", "I", "a", "one"), LogEntry("t", "8", "1", "I", "b", "two")]
    )

    def visible():
        rows = range(window.proxy.rowCount())
        return [window.proxy.index(r, 0).data(Qt.UserRole).message for r in rows]

    window._set_query_text("proc:spring")
    window._apply_query()
    assert visible() == ["one"]

    window.clear_filters()
    window.load_packages()
    assert window.package_box.findText("backboardd") >= 0
    window.package_box.setEditText("backboardd")
    window.apply_package_filter()
    window._apply_query()
    assert visible() == ["two"]


def test_a_name_for_a_process_with_no_rows_does_not_refilter(bench):
    window = bench.launch(phone())
    stream(window)
    reader = bench.readers[0]
    reader.batch_ready.emit([LogEntry("t", "7", "1", "I", "a", "one")])
    repaints = []
    window.model.dataChanged.connect(lambda *_args: repaints.append(1))

    reader.process_names.emit({"8": "backboardd"})
    assert repaints == []
    reader.process_names.emit({"7": "SpringBoard", "9": "kernel"})
    assert repaints == [1]
    assert window.model.process_names() == ["SpringBoard", "backboardd", "kernel"]


def test_an_iphone_that_drops_comes_back_with_new_lines(bench):
    window = bench.launch(phone())
    sess = stream(window)
    drop(bench, window)

    assert window.tab_bar.tabText(0) == "⚠ Lan"
    assert status(window) == "Device disconnected — waiting to reconnect…"
    assert sess.reconnect_timer.isActive()
    assert window.stream_btn.text() == "Stop"
    assert not window.clear_buffer_act.isEnabled()

    bench.go_ios.phones = [phone()]
    window._try_reconnect(sess)
    spin(lambda: len(bench.readers) == 2)

    assert status(window) == "iPhone back. Lines logged while it was away are missing."
    assert not sess.reconnect_timer.isActive()
    assert window.tab_bar.tabText(0) == "● Lan"
    bench.readers[1].batch_ready.emit([LogEntry("t", "1", "1", "I", "T", "new")])
    assert [e.message for e in window.model.all_entries()] == ["new"]


def test_a_background_iphone_tab_comes_back_without_moving_the_picker(bench):
    window = bench.launch(phone())
    sess = stream(window)
    window._new_tab()
    pick(window, "AAA")
    window.stream_btn.click()
    window.stream_btn.click()
    drop(bench, window)
    window.statusBar().showMessage("unchanged")
    bench.go_ios.phones = [phone()]
    window._try_reconnect(sess)
    spin(lambda: len(bench.readers) == 2 and not window.iphones.busy)

    assert sess.reader is bench.readers[1]
    assert window.device_box.currentData() == "AAA"
    assert status(window) == "unchanged"


def test_a_listing_begun_before_the_drop_does_not_resume(bench):
    window = bench.launch(phone())
    sess = stream(window)
    bench.go_ios.hold = True
    window.iphones.lister.poll("folder")
    spin(lambda: len(bench.go_ios.calls) == 2)
    bench.go_ios.phones = []
    bench.readers[0].stream_ended.emit()
    bench.go_ios.hold = False
    spin(lambda: not window.iphones.busy)

    assert len(bench.go_ios.calls) == 3
    assert sess.reader is None and len(bench.readers) == 1


def test_stop_while_waiting_does_not_resume(bench):
    window = bench.launch(phone())
    sess = stream(window)
    drop(bench, window)
    window.stream_btn.click()

    assert status(window) == "Stopped."
    assert items(window) == ["AAA", "This PC (debug output)"]
    bench.go_ios.phones = [phone()]
    refresh(window)
    assert len(bench.readers) == 1
    assert sess.reader is None and not sess.reconnect_timer.isActive()


def test_a_reader_error_stops_only_its_own_tab_and_runs_no_adb(bench, monkeypatch):
    window = bench.launch(phone())
    first = stream(window)
    window._new_tab()
    second = window._active
    window.capture.attach(second, FakeAdbReader("AAA"), serial="AAA")
    window._set_adb_missing(True)
    monkeypatch.setattr(window, "refresh_devices", lambda **_k: pytest.fail("looked for adb"))

    bench.readers[0].error.emit("device not found")

    assert first.reader is None and not first.want_stream and bench.readers[0].stopped
    assert second.reader is not None
    assert status(window) == "device not found"

    window.tab_bar.setCurrentIndex(0)
    window.device_box.setEnabled(True)
    stream(window)
    bench.readers[1].error.emit("trust lost")
    assert window.stream_btn.text() == "Start"
    assert status(window) == "trust lost"


def test_a_failing_listing_keeps_the_picker(bench):
    window = bench.launch(phone())
    bench.go_ios.error = RuntimeError("usbmuxd is not running")
    refresh(window)

    assert status(window) == "Could not list iPhones: usbmuxd is not running"
    assert items(window) == ["AAA", "Lan (iPhone)", "This PC (debug output)"]


def test_a_failing_reconnect_listing_is_not_announced(bench):
    window = bench.launch(phone())
    sess = stream(window)
    drop(bench, window)
    bench.go_ios.error = RuntimeError("usbmuxd is not running")
    window._try_reconnect(sess)
    spin(lambda: not window.iphones.busy)

    assert status(window) == "Device disconnected — waiting to reconnect…"


def test_refresh_says_it_is_looking_and_then_what_it_found(bench):
    window = bench.launch()
    bench.go_ios.phones = [phone()]
    bench.go_ios.hold = True
    window.refresh_btn.click()
    assert status(window) == "1 device(s) found. Looking for iPhones…"

    bench.go_ios.hold = False
    spin(lambda: not window.iphones.busy)
    assert status(window) == "2 device(s) found."
    assert window.device_box.currentData() == SERIAL


def test_a_message_shown_meanwhile_is_not_replaced(bench):
    bench.go_ios.hold = True
    window = bench.launch(phone(), settle=False)
    window.statusBar().showMessage("Settings applied.")
    bench.go_ios.hold = False
    spin(lambda: not window.iphones.busy)

    assert status(window) == "Settings applied."


def test_without_an_iphone_the_adb_message_stays(bench):
    bench.android = RuntimeError("boom")
    window = bench.launch()
    refresh(window)

    assert status(window).startswith("Could not list devices: boom")
    assert status(window).endswith("adb is installed elsewhere.")


def test_a_broken_adb_stays_reported_beside_a_listed_iphone(bench):
    bench.android = RuntimeError("boom")
    window = bench.launch()
    bench.go_ios.phones = [phone()]
    refresh(window)
    failure = (
        "Could not list devices: boom This PC is still available — set a custom adb path in "
        "Settings if adb is installed elsewhere."
    )
    assert items(window) == ["Lan (iPhone)", "This PC (debug output)"]
    assert status(window) == failure

    bench.go_ios.phones = [phone("unauthorized", "")]
    refresh(window)
    assert status(window) == f"{failure} Tap Trust on the iPhone, then press Refresh."

    bench.android = []
    refresh(window)
    assert status(window) == "1 device(s) found. Tap Trust on the iPhone, then press Refresh."


def test_looking_ends_when_go_ios_goes_away_meanwhile(bench, tmp_path):
    bench.go_ios.hold = True
    window = bench.launch(phone(), settle=False)
    assert status(window) == "1 device(s) found. Looking for iPhones…"
    window._apply_settings_values(window._collect_settings() | {"ios_tool_dir": str(tmp_path)})
    assert status(window) == "1 device(s) found."
    spin(lambda: not window.iphones.busy)
    assert items(window) == ["AAA", "This PC (debug output)"]


def test_a_failed_listing_does_not_hide_that_a_capture_started(bench):
    bench.go_ios.error = RuntimeError("usbmuxd is not running")
    bench.go_ios.hold = True
    window = bench.launch(settle=False)
    window.stream_btn.click()
    streaming = status(window)
    assert streaming.startswith("Streaming")
    bench.go_ios.hold = False
    spin(lambda: not window.iphones.busy)
    assert status(window) == streaming


def test_a_failed_listing_is_shown_after_settings_change_the_folder(bench, tmp_path):
    window = bench.launch()
    other = tmp_path / "other"
    other.mkdir()
    (other / "ios.exe").write_bytes(b"not a program")
    bench.go_ios.error = RuntimeError("usbmuxd is not running")
    window._apply_settings_values(window._collect_settings() | {"ios_tool_dir": str(other)})
    window.statusBar().showMessage("Settings applied.")
    spin(lambda: not window.iphones.busy)
    assert status(window) == "Could not list iPhones: usbmuxd is not running"


def test_the_diagnostics_log_never_names_the_iphone(bench, monkeypatch):
    lines = []
    log = SimpleNamespace(info=lambda text, *args: lines.append(text % args))
    window = bench.launch(phone())
    monkeypatch.setattr(bench.mw, "_log", log)
    stream(window)
    window.stream_btn.click()
    pick(window, "AAA")
    window.stream_btn.click()
    window.stream_btn.click()

    assert lines == [
        "Stopped stream (iPhone)",
        "Start requested (device='AAA')",
        "Stopped stream (device='AAA')",
    ]


def test_a_second_refresh_keeps_a_keyboard_pick(bench):
    window = bench.launch(phone())
    assert window.device_box.currentData() == "AAA"
    window.show()
    QTest.keyClick(window.device_box, Qt.Key_Down)
    assert window.device_box.currentData() == SERIAL

    refresh(window)
    assert window.device_box.currentData() == SERIAL
    QTest.keyClick(window.device_box, Qt.Key_Up)
    refresh(window)
    assert window.device_box.currentData() == "AAA"


def remember(bench, serial):
    bench.settings.write_text(json.dumps({"last_device": serial}), encoding="utf-8")


def saved(bench):
    return json.loads(bench.settings.read_text(encoding="utf-8"))["last_device"]


def test_a_remembered_iphone_is_selected_at_launch(bench):
    remember(bench, SERIAL)
    window = bench.launch(phone())

    assert window.device_box.currentData() == SERIAL
    window.close()
    assert saved(bench) == SERIAL


def test_quitting_before_the_list_arrives_keeps_the_remembered_iphone(bench):
    remember(bench, SERIAL)
    bench.go_ios.hold = True
    window = bench.launch(phone(), settle=False)

    assert window.device_box.currentData() == "AAA"
    window.refresh_btn.click()
    window.close()
    assert saved(bench) == SERIAL


def test_an_android_device_started_before_the_list_stays_selected(bench):
    remember(bench, SERIAL)
    bench.go_ios.hold = True
    window = bench.launch(phone(), settle=False)
    window.stream_btn.click()
    assert window.reader.serial == "AAA"
    bench.go_ios.hold = False
    spin(lambda: not window.iphones.busy)

    assert window.device_box.currentData() == "AAA"
    assert items(window) == ["AAA", "This PC (debug output)"]
    window.stream_btn.click()
    assert items(window) == ["AAA", "Lan (iPhone)", "This PC (debug output)"]
    assert window.device_box.currentData() == "AAA"
    assert status(window) == "Stopped."


def test_without_go_ios_nothing_runs_and_the_picker_is_as_before(bench, monkeypatch):
    bench.tool.unlink()
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("a process started"))
    window = bench.launch(phone())
    refresh(window)
    refresh(window)

    assert bench.go_ios.calls == []
    assert items(window) == ["AAA", "This PC (debug output)"]
    assert status(window) == "1 device(s) found."


def test_an_unsupported_system_does_not_look_for_iphones(bench, monkeypatch):
    monkeypatch.setattr(bench.ios_devices, "ios_supported", lambda _name: False)
    window = bench.launch(phone())

    assert bench.go_ios.calls == []
    assert items(window) == ["AAA", "This PC (debug output)"]


def test_a_changed_go_ios_folder_lists_again_and_a_wrong_one_removes_the_iphones(bench, tmp_path):
    window = bench.launch(phone())
    values = window._collect_settings()
    window._apply_settings_values(values | {"ios_tool_dir": str(tmp_path)})
    assert items(window) == ["AAA", "This PC (debug output)"]

    window._apply_settings_values(values | {"ios_tool_dir": str(bench.tool.parent)})
    spin(lambda: not window.iphones.busy)
    assert items(window) == ["AAA", "Lan (iPhone)", "This PC (debug output)"]


def test_a_listed_iphone_replaces_the_missing_adb_message(bench):
    bench.android = FileNotFoundError()
    window = bench.launch()
    assert window.empty_state.message().text == "adb not found."

    bench.go_ios.phones = [phone()]
    refresh(window)
    assert window.empty_state.message().text == NO_LOGS
    assert window.device_box.currentData() == SERIAL


def test_the_merged_view_leaves_iphones_out(bench):
    window = bench.launch(phone())
    window.start_merged()
    assert status(window) == "Merged view needs at least two connected devices."
    assert window.capture.extra_readers == []

    bench.android = [Device("AAA", "device"), Device("BBB", "device")]
    refresh(window)
    window.start_merged()
    assert [r.serial for r in window.capture.extra_readers] == ["AAA", "BBB"]


@pytest.fixture
def commands(monkeypatch):
    ran = []

    def run(command, *_args, **_kwargs):
        ran.append(" ".join(map(str, command)))
        return subprocess.CompletedProcess(command, 0, "", "")

    def launch(command, *_args, **_kwargs):
        ran.append(" ".join(map(str, command)))
        raise FileNotFoundError("adb")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", launch)
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("", True))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: ("", ""))
    return ran


def use_every_adb_action(window):
    window._capture_dumpsys()
    window._show_device_files()
    window._clear_device_buffer()
    window.clear_buffer_act.trigger()
    window._refresh_process_map()
    window._on_process_toggled(True)
    window._device_abi_for_native()
    window.start_merged()


def test_the_adb_actions_reach_adb_for_an_android_device(bench, commands):
    window = bench.launch(phone())
    window._capture_dumpsys()
    window._clear_device_buffer()
    window._refresh_process_map()
    window._device_abi_for_native()

    sent = " ".join(c for c in commands if "-s AAA" in c)
    assert [word in sent for word in ("dumpsys", "logcat -c", " ps", "getprop")] == [True] * 4


def test_no_adb_command_ever_carries_an_iphone(bench, commands):
    window = bench.launch(phone())
    pick(window, SERIAL)
    assert [act.isEnabled() for act in adb_actions(window)] == [False] * 5
    use_every_adb_action(window)

    window.process_action.setChecked(True)
    sess = stream(window)
    assert [act.isEnabled() for act in adb_actions(window)] == [False] * 5
    use_every_adb_action(window)

    drop(bench, window)
    monitored = len(commands)
    window._try_reconnect(sess)
    use_every_adb_action(window)
    spin(lambda: not window.iphones.busy)

    assert monitored == len(commands)
    assert commands == []
    assert window._crash_dialog is None and window._file_explorer is None


def test_this_pc_greys_the_view_menu_action_too(bench, commands):
    window = bench.launch()
    window.device_box.setCurrentIndex(window.device_box.findData(LOCAL_DBWIN))
    assert not window.clear_buffer_act.isEnabled()
    window.clear_buffer_act.trigger()
    window._clear_device_buffer()
    assert commands == []


def test_closing_a_streaming_iphone_tab_asks_by_name(bench, monkeypatch):
    window = bench.launch(phone())
    sess = stream(window)
    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **_k: asked.append(args[2]) or QMessageBox.No
    )
    window._confirm_close_streaming(sess)
    sess.stream_label = ""
    window._confirm_close_streaming(sess)

    assert asked == ["“Lan” is still capturing. Close the tab and stop it?"] * 2


def test_closing_zlog_stops_an_iphone_in_a_background_tab(bench):
    window = bench.launch(phone())
    sess = stream(window)
    window._new_tab()
    window.close()

    assert bench.readers[0].stopped
    assert sess.reader is None and not sess.want_stream


def test_a_long_name_is_cut_in_the_picker_and_the_tab_but_whole_in_the_tooltips(bench):
    name = "Điện thoại của Lan " * 11
    window = bench.launch(phone(name=name.strip()))
    window.show()
    width = window.device_box.width()
    stream(window)

    assert window.device_box.width() == width <= 400
    assert window.device_box.toolTip() == f"{name.strip()} (iPhone)"
    assert window.device_box.itemData(1, Qt.ToolTipRole) == f"{name.strip()} (iPhone)"
    assert window.tab_bar.tabText(0) == "● Điện thoại của Lan Đi…"
    assert window.tab_bar.tabToolTip(0) == f"{name.strip()} — streaming"


@pytest.fixture
def stalled(bench, monkeypatch):
    from zlog.ios import tool

    children = []
    launch = subprocess.Popen

    def start(_command, **options):
        children.append((launch([PYTHON, "-I", "-S", "-c", SLEEP], **options), alive()))
        return children[-1][0]

    def alive():
        return sum(child.poll() is None for child, _before in children)

    monkeypatch.setattr(tool.subprocess, "Popen", start)
    monkeypatch.setattr(bench.ios_devices, "list_ios_devices", tool.list_ios_devices)
    yield children
    for child, _before in children:
        if child.poll() is None:
            child.kill()
            child.wait(TIMEOUT)


SLEEP = "import time; time.sleep(120)"


def test_a_go_ios_that_never_answers_blocks_nothing_and_ends_with_zlog(bench, stalled):
    begun = time.monotonic()
    window = bench.launch(settle=False)
    assert window.iphones.busy
    spin(lambda: len(stalled) == 1)

    window.refresh_btn.click()
    window.refresh_btn.click()
    spin(lambda: len(stalled) == 2)
    sess = window._active
    sess.want_stream, sess.reconnect_serial = True, SERIAL
    for _ in range(3):
        window._try_reconnect(sess)
    assert time.monotonic() - begun < 5
    assert window.iphones.busy
    assert [before for _child, before in stalled] == [0, 0]
    assert len(stalled) == 2

    begun = time.monotonic()
    window.close()
    assert time.monotonic() - begun < 4
    assert [child.poll() is None for child, _before in stalled] == [False, False]


def test_two_refreshes_never_list_at_once(bench):
    bench.go_ios.hold = True
    window = bench.launch(phone(), settle=False)
    for _ in range(3):
        window.refresh_btn.click()
        spin(lambda: bench.go_ios.running == 1)
    bench.go_ios.hold = False
    spin(lambda: not window.iphones.busy)

    assert bench.go_ios.most_running == 1
    assert items(window) == ["AAA", "Lan (iPhone)", "This PC (debug output)"]


def open_and_close_the_palette(window):
    deadline = time.monotonic() + TIMEOUT
    closed = []

    def close():
        dialog = QApplication.activeModalWidget()
        if dialog is not None:
            closed.append(dialog.windowTitle())
            dialog.reject()
        elif time.monotonic() < deadline:
            QTimer.singleShot(5, close)

    QTimer.singleShot(0, close)
    window._open_command_palette()
    assert closed == ["Command Palette"]


def test_stop_works_after_the_palette(bench):
    window = bench.launch(phone())
    stream(window)
    open_and_close_the_palette(window)
    window.stream_btn.click()

    assert bench.readers[0].stopped
    assert status(window) == "Stopped."
    assert window.refresh_btn.isEnabled()
    assert window.stream_btn.text() == "Start"


def test_refresh_lists_an_iphone_after_the_palette(bench):
    window = bench.launch()
    open_and_close_the_palette(window)
    bench.go_ios.phones = [phone()]
    refresh(window)

    assert items(window) == ["AAA", "Lan (iPhone)", "This PC (debug output)"]


def test_closing_zlog_after_the_palette_stops_an_iphone_in_a_background_tab(bench):
    window = bench.launch(phone())
    sess = stream(window)
    window._new_tab()
    open_and_close_the_palette(window)
    window.close()

    assert bench.readers[0].stopped
    assert sess.reader is None and not sess.want_stream


CRASH_PHONE = """
import json, pathlib, sys
if sys.argv[1:3] == ["crash", "ls"]:
    print(json.dumps({"files": ["Shop-2026-01-02-030405.ips.synced"], "length": 1}))
else:
    header = {"app_name": "Shop", "bug_type": "309", "timestamp": "2026-01-02 03:04:05.00 +0700"}
    body = "    at com.example.app.a.a(SourceFile:1)\\n    #00 pc 1a2b  /system/lib/libnative.so"
    target = pathlib.Path(sys.argv[4]) / "Shop-2026-01-02-030405.ips.synced"
    target.write_bytes((json.dumps(header) + "\\n" + body).encode())
"""
CRASH_BODY = "    at com.example.app.a.a(SourceFile:1)\n    #00 pc 1a2b  /system/lib/libnative.so"


@pytest.fixture
def crash_phone(monkeypatch):
    from zlog.ios import tool

    launch = subprocess.Popen
    box = SimpleNamespace(script=CRASH_PHONE, commands=[], children=[])

    def start(command, **options):
        box.commands.append([str(part) for part in command])
        child = launch([PYTHON, "-I", "-S", "-c", box.script, *command[1:]], **options)
        box.children.append(child)
        return child

    monkeypatch.setattr(tool.subprocess, "Popen", start)
    yield box
    for child in box.children:
        if child.poll() is None:
            child.kill()
            child.wait(TIMEOUT)


def read_crashes(window):
    window.crash_reports_act.trigger()
    spin(lambda: window._crash_dialog._job is None)
    return window._crash_dialog


def test_crash_reports_open_for_a_ready_and_a_streaming_iphone(bench, crash_phone):
    window = bench.launch(phone())
    pick(window, SERIAL)
    assert window.crash_reports_act.isEnabled()
    dialog = read_crashes(window)
    assert dialog.windowTitle() == "Crash Reports: Lan"
    assert dialog.table.item(0, 1).text() == "Shop"
    assert dialog.status.text() == "1 of 1 report shown."
    dialog.close()

    stream(window)
    assert window.crash_reports_act.isEnabled()
    dialog = read_crashes(window)
    assert window.reader is bench.readers[0] and not bench.readers[0].stopped
    shown = [dialog.windowTitle(), dialog.status.text(), dialog.text.toPlainText()]
    assert UDID not in " ".join(shown)
    assert [(c[0], c[1:3], c[-1]) for c in crash_phone.commands] == [
        (str(bench.tool), ["crash", "ls"], f"--udid={UDID}"),
        (str(bench.tool), ["crash", "cp"], f"--udid={UDID}"),
    ] * 2


def test_a_slow_go_ios_leaves_the_window_responsive_while_reading_crashes(bench, crash_phone):
    crash_phone.script = SLEEP
    window = bench.launch(phone())
    pick(window, SERIAL)
    begun = time.monotonic()
    window.crash_reports_act.trigger()
    dialog = window._crash_dialog
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(1)
    spin(lambda: len(ticks) >= 20 and len(crash_phone.children) == 1)
    timer.stop()
    assert crash_phone.children[0].poll() is None
    assert dialog.status.text() == "Reading crash reports from Lan…"

    dialog.close_btn.click()
    assert window._crash_dialog is None
    spin(lambda: crash_phone.children[0].poll() is not None)
    assert time.monotonic() - begun < 15


def test_two_iphones_with_one_name_get_their_own_crash_reports(bench, crash_phone):
    window = bench.launch(phone(serial="ios:0000-11"), phone(serial="ios:0000-22"))
    pick(window, "ios:0000-11")
    first = read_crashes(window)
    window.crash_reports_act.trigger()
    assert window._crash_dialog is first

    pick(window, "ios:0000-22")
    second = read_crashes(window)
    assert second is not first
    assert second.windowTitle() == "Crash Reports: Lan"
    assert [c[-1] for c in crash_phone.commands] == ["--udid=0000-11"] * 2 + ["--udid=0000-22"] * 2


def test_an_android_device_beside_an_iphone_reads_its_crashes_through_adb(bench, commands):
    window = bench.launch(phone())
    pick(window, "AAA")
    dialog = read_crashes(window)

    assert isinstance(dialog.source, bench.mw.AdbCrashReportSource)
    assert dialog.windowTitle() == "Crash Reports: AAA"
    assert commands and all("-s AAA" in command for command in commands)


def test_closing_zlog_while_reading_crashes_ends_go_ios(bench, crash_phone):
    crash_phone.script = SLEEP
    window = bench.launch(phone())
    pick(window, SERIAL)
    window.crash_reports_act.trigger()
    spin(lambda: len(crash_phone.children) == 1)
    begun = time.monotonic()
    window.close()

    assert time.monotonic() - begun < 4
    assert crash_phone.children[0].poll() is not None


def test_loaded_symbols_leave_an_iphone_report_as_it_is(bench, crash_phone, tmp_path, monkeypatch):
    monkeypatch.setattr(bench.mw, "device_abi", lambda *_args: pytest.fail("asked for an ABI"))
    monkeypatch.setattr(
        bench.mw, "NativeSymbolResolver", lambda *_args, **_k: pytest.fail("looked up a symbol")
    )
    window = bench.launch(phone())
    window._symbolicator.mapping = parse_mapping(
        "com.example.app.MainActivity -> com.example.app.a:\n    void run() -> a\n"
    )
    window._symbols_dir = str(tmp_path)
    pick(window, SERIAL)
    dialog = read_crashes(window)

    assert dialog.text.toPlainText().endswith(CRASH_BODY)
    window._refresh_symbolication_display()
    assert dialog.text.toPlainText().endswith(CRASH_BODY)
