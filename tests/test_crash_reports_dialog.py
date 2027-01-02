from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from zlog.core.crash_reports import (
    CrashReport,
    CrashReportError,
    CrashReportList,
    filter_reports,
    report_file_name,
    symbolicate_report,
)
from zlog.core.ips_report import parse_ips
from zlog.core.proguard import parse_mapping
from zlog.core.symbolicate import Symbolicator

MAPPING = "com.example.app.MainActivity -> com.example.app.a:\n    void run() -> a\n"
OBFUSCATED = "java.lang.Error: x\n    at com.example.app.a.a(SourceFile:1)"
NATIVE = "    #00 pc 00001a2b  /system/lib/libnative.so (offset 0x1000)"


def report(name: str, text: str | None = None, **fields) -> CrashReport:
    values = {"time": "2026-12-30 10:11:12", "app": f"com.example.{name}", "kind": "Crash"}
    values |= {"reason": f"reason {name}", **fields}
    return CrashReport(id=name, text=text, **values)


class StandInSource:
    device_label = "Test phone"
    empty_message = "Nothing saved here."

    def __init__(self, reports=(), notice="", texts=None):
        self.result = CrashReportList(tuple(reports), notice)
        self.texts = texts or {}
        self.error = ""
        self.gate = threading.Event()
        self.gate.set()
        self.reads: list[str] = []
        self.threads: set[int] = set()
        self.cancelled = threading.Event()

    def _pass_gate(self):
        self.threads.add(threading.get_ident())
        assert self.gate.wait(10)
        if self.error:
            raise CrashReportError(self.error)

    def list_reports(self):
        self._pass_gate()
        return self.result

    def read_report(self, wanted):
        self.reads.append(wanted.id)
        self._pass_gate()
        return self.texts[wanted.id]

    def cancel(self):
        self.cancelled.set()
        self.gate.set()


def wait_for(qapp, condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        qapp.processEvents()


@pytest.fixture
def open_dialog(qapp):
    from PySide6.QtGui import QFont

    from zlog.core.crash_reports import ReportSymbols
    from zlog.ui import crash_reports_dialog as crd

    opened = []

    def build(source, symbolicator=None, redact=False, app_filter="", resolve=None):
        dialog = crd.CrashReportsDialog(
            source,
            ReportSymbols(symbolicator or Symbolicator()),
            lambda: redact,
            resolve or (lambda text, abi: None),
            QFont(),
            app_filter,
        )
        dialog.show()
        opened.append(dialog)
        return dialog

    yield build
    for dialog in opened:
        dialog.close()
    crd.stop_jobs()
    wait_for(qapp, lambda: not crd._live_jobs)


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    return MainWindow()


@pytest.fixture
def phone_window(window, monkeypatch):
    from zlog.core.devices import Device
    from zlog.ui import main_window as mw

    sources = []

    def build(serial, adb_path):
        source = StandInSource(window.reports)
        source.device_label = serial
        sources.append(source)
        return source

    monkeypatch.setattr(mw, "AdbCrashReportSource", build)
    window._populate_devices([Device("PHONE1", "device"), Device("PHONE2", "device")])
    window.sources = sources
    window.reports = [report("a", NATIVE, abi="armeabi-v7a")]
    return window


def loaded(qapp, dialog):
    wait_for(qapp, lambda: dialog._job is None)
    return dialog


def save_to(monkeypatch, path):
    from PySide6.QtWidgets import QFileDialog

    asked = []

    def answer(_parent, _title, name, _kinds):
        asked.append(name)
        return str(path), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", answer)
    return asked


def test_a_report_is_listed_opened_and_saved(qapp, open_dialog, tmp_path, monkeypatch):
    source = StandInSource([report("a"), report("b")], texts={"a": "text\u00a0of a", "b": "b"})
    dialog = loaded(qapp, open_dialog(source))
    assert dialog.table.rowCount() == 2
    assert dialog.table.item(0, 3).text() == "reason a"
    assert dialog.text.toPlainText() == "text of a"
    assert dialog.status.text() == "2 of 2 reports shown."
    assert source.reads == ["a"]

    path = tmp_path / "out.txt"
    asked = save_to(monkeypatch, path)
    dialog.save_btn.click()
    assert asked == ["crash-com.example.a-2026-12-30-10-11-12.txt"]
    assert path.read_text(encoding="utf-8") == "text\u00a0of a"
    assert dialog.status.text() == "Saved to out.txt."

    save_to(monkeypatch, tmp_path / "missing" / "out.txt")
    dialog.save_btn.click()
    assert dialog.status.text().startswith("Could not save: ")


def test_the_window_stays_responsive_while_fetching(qapp, open_dialog):
    from PySide6.QtCore import QTimer

    source = StandInSource([report("a", "text")])
    source.gate.clear()
    release = threading.Timer(3, source.gate.set)
    release.start()
    try:
        dialog = open_dialog(source)
        fired = []
        QTimer.singleShot(0, lambda: fired.append(source.gate.is_set()))
        wait_for(qapp, lambda: fired and source.threads)
        assert fired == [False]
        assert dialog.status.text() == "Reading crash reports from Test phone…"
        assert not dialog.refresh_btn.isEnabled()
        assert not dialog.save_btn.isEnabled()
    finally:
        release.cancel()
        source.gate.set()
    loaded(qapp, dialog)
    assert dialog.refresh_btn.isEnabled()
    assert dialog.save_btn.isEnabled()
    assert threading.get_ident() not in source.threads


def test_error_empty_and_filtered_to_nothing_each_say_so(qapp, open_dialog):
    broken = StandInSource()
    broken.error = "The phone is locked."
    assert loaded(qapp, open_dialog(broken)).status.text() == "The phone is locked."

    assert loaded(qapp, open_dialog(StandInSource())).status.text() == "Nothing saved here."

    partial = loaded(qapp, open_dialog(StandInSource(notice="Some are missing.")))
    assert partial.status.text() == "Some are missing."

    filtered = loaded(
        qapp, open_dialog(StandInSource([report("a", "x"), report("b", "y")]), app_filter="zzz")
    )
    assert filtered.status.text() == ("No reports match “zzz”. Clear the filter to see all 2.")
    assert filtered.text.toPlainText() == ""
    assert not filtered.save_btn.isEnabled()

    filtered.filter_edit.setText("EXAMPLE.B")
    assert filtered.text.toPlainText() == "y"
    assert filtered.status.text() == "1 of 2 reports shown."


def test_a_failed_refresh_keeps_the_earlier_list_and_says_so(qapp, open_dialog):
    source = StandInSource([report("a", "text")], notice="Partial.")
    dialog = loaded(qapp, open_dialog(source))
    assert dialog.status.text() == "1 of 1 report shown. Partial."
    source.error = "Unplugged."
    dialog.refresh_btn.click()
    loaded(qapp, dialog)
    assert dialog.table.rowCount() == 1
    assert dialog.text.toPlainText() == "text"
    assert dialog.status.text() == "Unplugged. The list above is from the earlier read."
    assert dialog.save_btn.isEnabled()


def test_a_refresh_keeps_the_selected_report(qapp, open_dialog):
    source = StandInSource([report("a", "text a"), report("b", "text b")])
    dialog = loaded(qapp, open_dialog(source))
    dialog.table.selectRow(1)
    source.result = CrashReportList((report("new", "n"), *source.result.reports))
    dialog.refresh_btn.click()
    loaded(qapp, dialog)
    assert dialog.table.currentRow() == 2
    assert dialog.text.toPlainText() == "text b"


def test_selecting_another_report_while_one_is_read_shows_the_later_one(qapp, open_dialog):
    names = ("first", "a", "b")
    source = StandInSource([report(n) for n in names], texts={n: f"text {n}" for n in names})
    dialog = loaded(qapp, open_dialog(source))
    source.gate.clear()
    dialog.table.selectRow(1)
    assert dialog.text.placeholderText() == "Reading report…"
    assert not dialog.save_btn.isEnabled()
    dialog.table.selectRow(2)
    source.gate.set()
    wait_for(qapp, lambda: dialog.text.toPlainText())
    assert dialog.text.toPlainText() == "text b"
    assert source.reads == ["first", "a", "b"]


def test_a_report_that_cannot_be_read_says_why(qapp, open_dialog):
    source = StandInSource([report("a", "text"), report("b")])
    dialog = loaded(qapp, open_dialog(source))
    source.error = "Lost it."
    dialog.table.selectRow(1)
    loaded(qapp, dialog)
    assert dialog.status.text() == "Lost it."
    assert dialog.text.toPlainText() == ""
    assert not dialog.save_btn.isEnabled()


def test_a_mapping_changes_shown_and_saved_text(qapp, open_dialog, tmp_path, monkeypatch):
    symbolicator = Symbolicator()
    dialog = loaded(qapp, open_dialog(StandInSource([report("a", OBFUSCATED)]), symbolicator))
    assert "com.example.app.a.a" in dialog.text.toPlainText()

    symbolicator.mapping = parse_mapping(MAPPING)
    dialog.refresh_text()
    assert "MainActivity.run" in dialog.text.toPlainText()
    path = tmp_path / "out.txt"
    save_to(monkeypatch, path)
    dialog.save()
    assert "MainActivity.run" in path.read_text(encoding="utf-8")

    symbolicator.mapping = None
    dialog.refresh_text()
    assert dialog.text.toPlainText() == OBFUSCATED


def test_redrawing_keeps_the_scroll_position(qapp, open_dialog):
    symbolicator = Symbolicator()
    body = "\n".join([OBFUSCATED] * 200)
    dialog = loaded(qapp, open_dialog(StandInSource([report("a", body)]), symbolicator))
    dialog.text.verticalScrollBar().setValue(120)
    symbolicator.mapping = parse_mapping(MAPPING)
    dialog.refresh_text()
    assert "MainActivity" in dialog.text.toPlainText()
    assert dialog.text.verticalScrollBar().value() == 120


def test_redact_masks_the_saved_report(qapp, open_dialog, tmp_path, monkeypatch):
    source = StandInSource([report("a", "mail bob@example.com from 10.0.0.1")])
    dialog = loaded(qapp, open_dialog(source, redact=True))
    path = tmp_path / "out.txt"
    save_to(monkeypatch, path)
    dialog.save()
    assert path.read_text(encoding="utf-8") == "mail [email] from [ip]"
    assert "bob@example.com" in dialog.text.toPlainText()


@pytest.mark.parametrize("redact", [False, True])
def test_a_saved_iphone_report_holds_the_facts_and_the_whole_file(
    qapp, open_dialog, tmp_path, monkeypatch, redact
):
    raw = (
        '{"app_name":"Shop","bundleID":"com.example.shop","bug_type":"309"}\n'
        '{"asi":{"Shop":["sent by bob@example.com"]},\n"uptime":7}\n'
    )
    listed = parse_ips("Shop-2026-01-02-030405.ips.synced", raw)
    dialog = loaded(qapp, open_dialog(StandInSource([listed]), redact=redact))
    path = tmp_path / "out.txt"
    asked = save_to(monkeypatch, path)
    dialog.save()

    mail = "[email]" if redact else "bob@example.com"
    assert asked == ["crash-Shop-2026-01-02-03-04-05.txt"]
    assert path.read_text(encoding="utf-8") == (
        "App:      Shop (com.example.shop)\n"
        f"Message:  sent by {mail}\n"
        "\n"
        "Full report:\n"
        '{"app_name":"Shop","bundleID":"com.example.shop","bug_type":"309"}\n'
        f'{{"asi":{{"Shop":["sent by {mail}"]}},\n"uptime":7}}\n'
    )


def test_closing_while_fetching_cancels_and_ignores_a_late_result(qapp, open_dialog):
    from zlog.ui import crash_reports_dialog as crd

    source = StandInSource([report("a", "text")])
    source.gate.clear()
    dialog = open_dialog(source)
    dialog.close()
    assert source.cancelled.is_set()
    crd.stop_jobs()
    wait_for(qapp, lambda: not crd._live_jobs)
    assert dialog.table.rowCount() == 0
    dialog._on_listed(source.result)
    assert dialog.table.rowCount() == 0


def test_closing_one_window_leaves_the_fetch_of_another_running(qapp, open_dialog):
    from zlog.ui import crash_reports_dialog as crd

    source = StandInSource([report("a", "text")])
    source.gate.clear()
    dialog = open_dialog(source)
    crd.stop_jobs()
    assert not source.cancelled.is_set()
    source.gate.set()
    assert loaded(qapp, dialog).text.toPlainText() == "text"


def test_device_text_is_shown_literally(qapp, open_dialog):
    from PySide6.QtCore import Qt

    source = StandInSource([report("a", "<b>x</b>", app="<b>x</b>")], notice="<i>n</i>")
    dialog = loaded(qapp, open_dialog(source))
    assert dialog.text.toPlainText() == "<b>x</b>"
    assert dialog.table.item(0, 1).text() == "<b>x</b>"
    assert "&lt;b&gt;x&lt;/b&gt;" in dialog.table.item(0, 1).toolTip()
    assert dialog.status.textFormat() == Qt.PlainText


def test_the_report_text_gets_most_of_the_height(qapp, open_dialog):
    dialog = loaded(qapp, open_dialog(StandInSource([report("a", "text")])))
    table_height, text_height = dialog.splitter.sizes()
    assert text_height > table_height
    dialog.resize(dialog.width(), dialog.height() + 200)
    qapp.processEvents()
    assert dialog.splitter.sizes()[0] == table_height


def test_keyboard_only_use(qapp, open_dialog, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    source = StandInSource([report("a", "text a"), report("b", "text b")])
    dialog = loaded(qapp, open_dialog(source))
    dialog.activateWindow()
    saves = save_to(monkeypatch, "")
    assert dialog.focusWidget() is dialog.table

    QTest.keyClick(dialog.table, Qt.Key_Down)
    assert dialog.text.toPlainText() == "text b"
    QTest.keyClick(dialog.table, Qt.Key_Tab)
    assert dialog.focusWidget() is dialog.text
    QTest.keyClick(dialog.text, Qt.Key_Return)
    assert len(saves) == 1
    QTest.keyClick(dialog.text, Qt.Key_Tab)
    assert dialog.focusWidget() is dialog.save_btn
    QTest.keyClick(dialog.save_btn, Qt.Key_Tab)
    assert dialog.focusWidget() is dialog.close_btn

    dialog.filter_edit.setFocus()
    QTest.keyClick(dialog.filter_edit, Qt.Key_Return)
    assert dialog.focusWidget() is dialog.table
    assert len(saves) == 1
    QTest.keyClick(dialog.table, Qt.Key_Return)
    assert len(saves) == 2
    QTest.keyClick(dialog.table, Qt.Key_Escape)
    assert not dialog.isVisible()


def test_filter_matches_app_and_reason_and_keeps_reports_without_an_app():
    reports = [report("shop"), report("mail", reason="Boom"), report("log", app="")]
    assert [r.id for r in filter_reports(reports, " SHOP ")] == ["shop", "log"]
    assert [r.id for r in filter_reports(reports, "boom")] == ["mail", "log"]
    assert filter_reports(reports, "") == reports


def test_symbolicating_a_logcat_line_keeps_its_prefix():
    symbolicator = Symbolicator()
    symbolicator.mapping = parse_mapping(MAPPING)
    prefix = "12-30 10:00:00.000  42  42 E AndroidRuntime: "
    text = f"{prefix}    at com.example.app.a.a(SourceFile:1)\n\nplain"
    shown = symbolicate_report(text, symbolicator).split("\n")
    assert shown[0].startswith(prefix)
    assert "MainActivity.run" in shown[0]
    assert shown[1:] == ["", "plain"]


def test_file_names_are_safe_on_windows():
    assert report_file_name(report("a", app='a<b>:"/\\|?*c', time="")) == "crash-a-b--------c.txt"
    assert report_file_name(report("a", app="CON", time="")) == "crash-CON.txt"
    assert report_file_name(report("a", app="", time="")) == "crash-report.txt"
    assert report_file_name(report("a", app="../..", time="")) == "crash-report.txt"
    assert "ứng" in report_file_name(report("a", app="ứng dụng", time=""))
    assert len(report_file_name(report("a", app="x" * 400))) < 140


def test_the_dialog_does_not_depend_on_adb():
    import inspect

    from zlog.ui import crash_reports_dialog as crd

    assert "import zlog.adb" not in inspect.getsource(crd)
    assert "from zlog.adb" not in inspect.getsource(crd)


def test_the_action_is_greyed_for_this_pc_and_enabled_for_a_phone(phone_window, monkeypatch):
    from zlog.core.devices import Device
    from zlog.ui import main_window as mw

    assert phone_window.crash_reports_act.isEnabled()
    monkeypatch.setattr(mw, "is_supported", lambda: True)
    phone_window._populate_devices([Device("PHONE1", "device")])
    phone_window.device_box.setCurrentIndex(phone_window.device_box.count() - 1)
    assert not phone_window.crash_reports_act.isEnabled()
    phone_window._show_crash_reports()
    assert phone_window._crash_dialog is None


def test_no_device_says_to_select_one(window):
    window.device_box.clear()
    window._show_crash_reports()
    assert window.statusBar().currentMessage() == (
        "Select a device first to read its crash reports."
    )
    assert window._crash_dialog is None


def test_the_window_raises_replaces_and_closes_the_dialog(qapp, phone_window):
    from zlog.ui import crash_reports_dialog as crd

    phone_window.device_box.setCurrentIndex(phone_window.device_box.findData("PHONE1"))
    phone_window.package_box.setEditText("com.example.a")
    phone_window.crash_reports_act.trigger()
    first = phone_window._crash_dialog
    assert first.windowTitle() == "Crash Reports: PHONE1"
    assert first.filter_edit.text() == "com.example.a"
    assert not first.isModal()
    phone_window.crash_reports_act.trigger()
    assert phone_window._crash_dialog is first

    phone_window.device_box.setCurrentIndex(phone_window.device_box.findData("PHONE2"))
    phone_window.crash_reports_act.trigger()
    second = phone_window._crash_dialog
    assert second is not first
    assert second.source.device_label == "PHONE2"
    loaded(qapp, second)
    second.source.gate.clear()
    second.refresh()
    phone_window.close()
    assert second.source.cancelled.is_set()
    assert phone_window._crash_dialog is None
    wait_for(qapp, lambda: not crd._live_jobs)


@pytest.fixture
def two_abi_window(phone_window, tmp_path, monkeypatch):
    from zlog.ui import main_window as mw

    symbols = tmp_path / "symbols"
    for abi in ("arm64-v8a", "armeabi-v7a"):
        (symbols / abi).mkdir(parents=True)
        (symbols / abi / "libnative.so").write_bytes(b"")
    lookups = []

    class RecordingResolver(mw.NativeSymbolResolver):
        def __init__(self, pairs, symbols_dir, exe, abi, parent=None):
            lookups.append(abi)
            super().__init__(pairs, symbols_dir, exe, abi, parent)

        def _resolve_one_library(self, so_path, offsets):
            return {offset: f"from_{Path(so_path).parent.name}+1" for offset in offsets}

    monkeypatch.setattr(mw, "NativeSymbolResolver", RecordingResolver)
    monkeypatch.setattr(mw, "device_abi", lambda *_args: "arm64-v8a")
    phone_window._symbols_dir = str(symbols)
    phone_window.lookups = lookups
    yield phone_window
    phone_window.close()


def settle(qapp, window):
    loaded(qapp, window._crash_dialog)
    wait_for(qapp, lambda: not window._native_resolvers)


def live_frame(qapp, window):
    from zlog.core.models import LogEntry

    entry = LogEntry("12-30 10:00:00.000", "1", "1", "F", "DEBUG", NATIVE)
    window.model.append_entries([entry])
    window._maybe_resolve_native_frames([entry])
    wait_for(qapp, lambda: not window._native_resolvers)
    window.table.selectRow(0)
    window._update_detail(window.table.currentIndex())
    return window.detail.toPlainText()


@pytest.mark.parametrize("abi", ["", "armeabi-v7a"])
def test_a_report_does_not_change_the_symbols_of_the_live_log(qapp, two_abi_window, abi):
    two_abi_window.reports = [report("a", NATIVE, abi=abi)]
    two_abi_window._show_crash_reports()
    settle(qapp, two_abi_window)
    assert "libnative.so (from_arm64-v8a+1)" in live_frame(qapp, two_abi_window)


def test_reports_with_different_abis_keep_their_own_symbols(qapp, two_abi_window):
    two_abi_window.reports = [
        report("log", NATIVE, abi=""),
        report("v7", NATIVE, abi="armeabi-v7a"),
        report("v8", NATIVE, abi="arm64-v8a"),
    ]
    two_abi_window._show_crash_reports()
    settle(qapp, two_abi_window)
    dialog = two_abi_window._crash_dialog
    shown = []
    for row in (0, 1, 2, 1, 0):
        dialog.table.selectRow(row)
        settle(qapp, two_abi_window)
        shown.append(dialog.text.toPlainText().partition("libnative.so ")[2])
    assert shown == [
        "(offset 0x1000)",
        "(from_armeabi-v7a+1)",
        "(from_arm64-v8a+1)",
        "(from_armeabi-v7a+1)",
        "(offset 0x1000)",
    ]


def test_a_missing_symbol_is_looked_up_once(qapp, two_abi_window):
    two_abi_window.reports = [report("log", NATIVE, abi="")]
    two_abi_window._show_crash_reports()
    settle(qapp, two_abi_window)
    for _ in range(3):
        two_abi_window._refresh_symbolication_display()
        settle(qapp, two_abi_window)
    assert two_abi_window.lookups == [""]


def test_a_native_frame_shows_its_symbol_without_asking_the_phone_for_its_abi(
    qapp, phone_window, tmp_path, monkeypatch
):
    from zlog.ui import main_window as mw

    asked = []

    class FakeSignal:
        def connect(self, slot):
            self.slot = slot

    class FakeResolver:
        def __init__(self, pairs, symbols_dir, exe, abi, parent=None):
            asked.append(abi)
            self.pairs = pairs
            self.resolved = FakeSignal()

        def start(self):
            self.resolved.slot({pair: "crash_handler+16" for pair in self.pairs})

    def no_abi(*_args):
        raise AssertionError("device_abi was called")

    monkeypatch.setattr(mw, "NativeSymbolResolver", FakeResolver)
    monkeypatch.setattr(mw, "device_abi", no_abi)
    monkeypatch.setattr(
        mw.QFileDialog, "getExistingDirectory", lambda *_args, **_kwargs: str(tmp_path)
    )
    phone_window._show_crash_reports()
    dialog = loaded(qapp, phone_window._crash_dialog)
    assert "crash_handler" not in dialog.text.toPlainText()

    phone_window._load_native_symbols_dir()
    assert "libnative.so (crash_handler+16)" in dialog.text.toPlainText()
    assert asked == ["armeabi-v7a"]
    phone_window.close()
