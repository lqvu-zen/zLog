from __future__ import annotations

import hashlib
import io
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest


def archive() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("ios.exe", b"program")
    return buffer.getvalue()


class StandInServer:
    def __init__(self, data: bytes, with_size=True):
        self._data = data
        self.headers = {"Content-Length": str(len(data))} if with_size else {}
        self.error: Exception | None = None
        self.gate = threading.Event()
        self.gate.set()
        self.requests: list[str] = []

    def open(self, request, timeout):
        self.requests.append(request.full_url)
        if self.error is not None:
            raise self.error
        self._parts = [self._data[:20], self._data[20:]]
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self, _size):
        if len(self._parts) == 1:
            assert self.gate.wait(10)
        return self._parts.pop(0) if self._parts else b""


def wait_for(qapp, condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        qapp.processEvents()


def shown(label) -> str:
    return "" if label.isHidden() else label.text().replace("\u200b", "")


class Setup:
    def __init__(self, qapp, module, app_data: Path, server: StandInServer):
        self.qapp = qapp
        self.module = module
        self.app_data = app_data
        self.server = server
        self.setting = ""
        self.service_ready = False
        self.program = app_data / "go-ios" / "ios.exe"

    def open(self, settle=True):
        self.dialog = self.module.IosSetupDialog(lambda: self.setting, str(self.app_data))
        self.dialog.show()
        if settle:
            self.settle()
        return self.dialog

    def settle(self):
        dialog = self.dialog
        wait_for(self.qapp, lambda: not dialog.is_downloading and dialog._check is None)

    def settle_jobs(self):
        wait_for(self.qapp, lambda: not self.module._live_jobs)

    def hold_download(self):
        self.server.gate.clear()
        self.dialog.download_btn.click()
        wait_for(self.qapp, lambda: "MB" in shown(self.dialog.tool_message))


@pytest.fixture
def setup(qapp, tmp_path, monkeypatch):
    from zlog.ui import adb_fetcher, ios_setup_dialog

    server = StandInServer(archive())
    state = Setup(qapp, ios_setup_dialog, tmp_path / "data", server)
    monkeypatch.setattr(adb_fetcher, "urlopen", server.open)
    monkeypatch.setattr(ios_setup_dialog, "GO_IOS_SHA256", hashlib.sha256(server._data).hexdigest())
    monkeypatch.setattr(ios_setup_dialog, "device_service_ready", lambda: state.service_ready)
    yield state
    server.gate.set()
    if hasattr(state, "dialog"):
        state.dialog.close()
    state.settle_jobs()


@pytest.mark.parametrize("tool_ready", [True, False])
@pytest.mark.parametrize("service_ready", [True, False])
def test_each_line_says_ready_or_missing(setup, tool_ready, service_ready):
    if tool_ready:
        setup.program.parent.mkdir(parents=True)
        setup.program.write_bytes(b"program")
    setup.service_ready = service_ready
    dialog = setup.open()

    assert shown(dialog.tool_state) == f"go-ios: {'Ready' if tool_ready else 'Missing'}"
    assert shown(dialog.tool_message) == ("Downloaded by zLog." if tool_ready else "")
    assert dialog.download_btn.isHidden() is tool_ready
    assert dialog.download_btn.isEnabled() is not tool_ready
    expected = "Ready" if service_ready else "Missing"
    assert shown(dialog.service_state) == f"Apple's device service: {expected}"
    assert dialog.service_link.isHidden() is service_ready
    assert setup.server.requests == []


def test_the_check_runs_off_the_ui_thread_and_says_so(setup, monkeypatch):
    gate = threading.Event()
    threads = []

    def probe():
        threads.append(threading.get_ident())
        assert gate.wait(10)
        return True

    monkeypatch.setattr(setup.module, "device_service_ready", probe)
    dialog = setup.open(settle=False)
    assert shown(dialog.tool_state) == "go-ios: Checking…"
    assert shown(dialog.service_state) == "Apple's device service: Checking…"
    assert not dialog.refresh_btn.isEnabled()
    assert not dialog.download_btn.isEnabled()
    gate.set()
    setup.settle()
    assert shown(dialog.service_state) == "Apple's device service: Ready"
    assert dialog.refresh_btn.isEnabled()
    assert threads and threading.get_ident() not in threads


def test_the_licence_is_named_before_the_download_button(setup):
    dialog = setup.open()
    assert "go-ios 1.3.2, MIT licence" in shown(dialog.tool_about)
    assert dialog.tool_about.geometry().bottom() < dialog.download_btn.geometry().top()


def test_a_settings_folder_without_the_program_is_named(setup, tmp_path):
    setup.program.parent.mkdir(parents=True)
    setup.program.write_bytes(b"program")
    dialog = setup.open()
    width = dialog.width()
    setup.setting = str(tmp_path / ("très_long_dossier_" * 12))
    dialog.refresh_btn.click()
    setup.settle()

    assert shown(dialog.tool_state) == "go-ios: Missing"
    assert f"ios.exe is not in {setup.setting}," in shown(dialog.tool_message)
    assert dialog.tool_message.toolTip() == setup.setting
    assert not dialog.download_btn.isEnabled()
    assert dialog.width() == width
    message = dialog.tool_message
    assert message.height() >= message.heightForWidth(message.width())


def test_refresh_sees_a_folder_just_set_in_settings(setup, tmp_path):
    dialog = setup.open()
    folder = tmp_path / "tools"
    folder.mkdir()
    (folder / "ios.exe").write_bytes(b"program")
    setup.setting = str(folder)
    setup.service_ready = True
    dialog.refresh_btn.setFocus()
    dialog.refresh_btn.click()
    setup.settle()

    assert shown(dialog.tool_state) == "go-ios: Ready"
    assert shown(dialog.tool_message).startswith(str(folder))
    assert shown(dialog.service_state) == "Apple's device service: Ready"
    assert dialog.focusWidget() is dialog.refresh_btn


def test_a_finished_download_turns_the_line_to_ready(setup):
    dialog = setup.open()
    dialog.download_btn.click()
    setup.settle()

    assert setup.server.requests == [setup.module.GO_IOS_URL]
    assert setup.program.read_bytes() == b"program"
    assert shown(dialog.tool_state) == "go-ios: Ready"
    assert shown(dialog.tool_message) == "go-ios 1.3.2 installed."
    assert dialog.download_btn.isHidden()
    assert dialog.focusWidget() is dialog.close_btn


def test_a_download_shows_its_progress(setup):
    dialog = setup.open()
    setup.hold_download()

    assert shown(dialog.tool_message) == "Downloading: 0.0 of 0.0 MB"
    assert not dialog.progress.isHidden()
    assert (dialog.progress.value(), dialog.progress.maximum()) == (20, len(archive()))
    assert not dialog.cancel_btn.isHidden()
    assert not dialog.download_btn.isEnabled()
    assert not dialog.refresh_btn.isEnabled()
    assert dialog.focusWidget() is dialog.cancel_btn


def test_a_download_of_unknown_size_shows_a_busy_bar(setup):
    setup.server.headers = {}
    dialog = setup.open()
    setup.hold_download()

    assert shown(dialog.tool_message) == "Downloading: 0.0 MB"
    assert (dialog.progress.minimum(), dialog.progress.maximum()) == (0, 0)


def test_a_failed_download_says_why_and_can_be_tried_again(setup):
    dialog = setup.open()
    setup.server.error = OSError("no network")
    dialog.download_btn.click()
    setup.settle()

    assert shown(dialog.tool_state) == "go-ios: Missing"
    assert shown(dialog.tool_message) == (
        "Download failed: no network. Press Download go-ios to try again."
    )
    assert dialog.focusWidget() is dialog.download_btn
    setup.server.error = None
    dialog.download_btn.click()
    setup.settle()
    assert shown(dialog.tool_state) == "go-ios: Ready"
    assert "failed" not in shown(dialog.tool_message)


def test_a_wrong_hash_installs_nothing(setup, monkeypatch):
    monkeypatch.setattr(setup.module, "GO_IOS_SHA256", "0" * 64)
    dialog = setup.open()
    dialog.download_btn.click()
    setup.settle()

    assert shown(dialog.tool_state) == "go-ios: Missing"
    assert "failed verification" in shown(dialog.tool_message)
    assert not setup.program.exists()


@pytest.mark.parametrize("how", ["button", "escape"])
def test_cancelling_a_download_installs_nothing(setup, how):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    dialog = setup.open()
    setup.hold_download()
    if how == "button":
        dialog.cancel_btn.click()
    else:
        QTest.keyClick(dialog, Qt.Key_Escape)

    assert dialog.isVisible()
    assert shown(dialog.tool_message) == "Cancelling…"
    assert not dialog.cancel_btn.isEnabled()
    assert dialog.focusWidget() is dialog.close_btn
    setup.server.gate.set()
    setup.settle()

    assert shown(dialog.tool_state) == "go-ios: Missing"
    assert shown(dialog.tool_message) == "Download cancelled. Nothing was installed."
    assert dialog.download_btn.isEnabled()
    assert dialog.focusWidget() is dialog.download_btn
    assert dialog.cancel_btn.isHidden()
    assert not setup.program.exists()


def test_closing_during_a_download_installs_nothing(setup):
    dialog = setup.open()
    setup.hold_download()
    dialog.close_btn.click()
    assert not dialog.isVisible()
    setup.server.gate.set()
    setup.settle_jobs()
    assert not setup.program.exists()


def test_the_links_open_their_pages(setup, monkeypatch):
    opened = []
    monkeypatch.setattr(
        setup.module.QDesktopServices, "openUrl", lambda url: opened.append(url.toString())
    )
    dialog = setup.open()
    dialog.service_link.click()
    dialog.tool_link.click()
    assert opened == [
        "https://apps.microsoft.com/detail/9np83lwlpz9k",
        "https://github.com/danielpaulus/go-ios",
    ]


@pytest.fixture
def launch(setup, tmp_path, monkeypatch):
    from zlog.ui import main_window
    from zlog.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(MainWindow, "_adb_data_dir", lambda self: str(setup.app_data))
    monkeypatch.setattr(shutil, "which", lambda name: None)

    def start(platform):
        monkeypatch.setattr(main_window.sys, "platform", platform)
        return MainWindow()

    return start


def test_launching_without_go_ios_asks_nothing_and_starts_nothing(qapp, setup, launch, monkeypatch):
    from PySide6.QtWidgets import QDialog, QMessageBox

    started, asked, probed = [], [], []

    def refuse(args, *_a, **_k):
        started.append(args if isinstance(args, str) else " ".join(map(str, args)))
        raise FileNotFoundError(started[-1])

    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(setup.module, "device_service_ready", lambda: probed.append(1))
    monkeypatch.setattr(QDialog, "exec", lambda self: asked.append(self) and 0)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: asked.append(self) and 0)
    for name in ("question", "information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **k: asked.append(a))

    window = launch("win32")
    window.show()
    until = time.monotonic() + 0.3
    wait_for(qapp, lambda: time.monotonic() > until)

    assert window._adb_missing is True
    assert window._ios_setup_dialog is None
    assert window.findChildren(QDialog) == []
    assert asked == []
    assert probed == []
    assert setup.server.requests == []
    assert not any("ios" in command.lower() for command in started)


@pytest.mark.parametrize(("platform", "offered"), [("win32", True), ("linux", False)])
def test_the_action_is_in_file_and_the_palette_only_on_windows(launch, platform, offered):
    window = launch(platform)
    file_action = next(act for act in window.menuBar().actions() if act.text() == "&File")
    file_menu = file_action.menu()
    labels = [act.text() for act in file_menu.actions()]
    assert ("Set &up iPhone…" in labels) is offered
    assert ("Set up iPhone" in dict(window._all_commands())) is offered


def test_the_action_opens_one_dialog_and_raises_it(qapp, setup, launch):
    window = launch("win32")
    window.ios_setup_act.trigger()
    first = window._ios_setup_dialog
    assert first.isVisible() and not first.isModal()
    window.ios_setup_act.trigger()
    assert window._ios_setup_dialog is first
    first.close()
    assert window._ios_setup_dialog is None


def test_the_dialog_reads_the_folder_in_settings(setup, launch):
    window = launch("win32")
    window._apply_settings_values(window._collect_settings() | {"ios_tool_dir": "C:/none"})
    window.ios_setup_act.trigger()
    setup.dialog = window._ios_setup_dialog
    setup.settle()
    assert "ios.exe is not in C:/none," in shown(setup.dialog.tool_message)


def test_closing_zlog_during_a_download_installs_nothing(setup, launch):
    window = launch("win32")
    window.ios_setup_act.trigger()
    setup.dialog = dialog = window._ios_setup_dialog
    setup.settle()
    setup.hold_download()
    threading.Timer(0.2, setup.server.gate.set).start()
    window.close()
    assert all(job.isFinished() for job in setup.module._live_jobs)
    assert not setup.program.exists()
    assert not dialog.isVisible()
    del setup.dialog


STALLED_RUN = """
import sys
import time
from pathlib import Path

from PySide6.QtCore import QTimer

from zlog import app
from zlog.ui import adb_fetcher, ios_setup_dialog
from zlog.ui.main_window import MainWindow

stalled, close_dialog_first, folder = sys.argv[1], sys.argv[2] == "dialog", sys.argv[3]
sys.argv = sys.argv[:1]
started = []


def stall(*_args, **_kwargs):
    started.append(time.monotonic())
    time.sleep(120)


MainWindow._settings_path = lambda self: Path(folder, "settings.json")
MainWindow._adb_data_dir = lambda self: folder
MainWindow.refresh_devices = lambda self, *args, **kwargs: None
app._config_dir = lambda: folder
ios_setup_dialog.device_service_ready = lambda: False
if stalled == "download":
    adb_fetcher.urlopen = stall
elif stalled == "check":
    ios_setup_dialog.has_ios_tool = stall
else:
    adb_fetcher._fetch = lambda *_args: b""
    adb_fetcher.verify_download = lambda *_args: True
    adb_fetcher._unpack = stall


def drive():
    window = next(w for w in app.QApplication.topLevelWidgets() if isinstance(w, MainWindow))
    dialog = window._ios_setup_dialog
    if dialog is None:
        window._show_ios_setup()
    elif started:
        timer.stop()
        if close_dialog_first:
            dialog.close()
        closing = time.monotonic()
        window.close()
        print(f"closed in {time.monotonic() - closing:.2f}", flush=True)
    else:
        dialog.download()


timer = QTimer()
timer.timeout.connect(drive)
QTimer.singleShot(0, lambda: timer.start(20))
sys.exit(app.main())
"""


@pytest.mark.parametrize("first", ["dialog", "zlog"])
@pytest.mark.parametrize("stalled", ["download", "check", "unpack"])
def test_closing_zlog_while_a_job_is_stalled_exits_cleanly(tmp_path, stalled, first):
    script = tmp_path / "stalled_run.py"
    script.write_text(STALLED_RUN, encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    run = subprocess.run(
        [sys.executable, str(script), stalled, first, str(data)],
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert run.returncode == 0, run.stderr
    assert "Destroyed while thread" not in run.stderr
    assert float(run.stdout.split("closed in ")[1]) < 3
    assert not (data / "go-ios").exists()
