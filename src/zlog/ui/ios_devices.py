from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, QThread, Signal

from zlog.core.applog import get_logger
from zlog.core.devices import Device, is_ios_source, is_serial_streamable
from zlog.core.iostool import has_ios_tool, ios_supported, managed_ios_dir, resolve_ios_tool
from zlog.ios.reader import IosLogReader
from zlog.ios.tool import list_ios_devices
from zlog.ui.adb_fetcher import run_detached

_log = get_logger()

_STOP_GRACE_SECONDS = 2.0
_LOOKING = "Looking for iPhones…"
_BACK = "iPhone back. Lines logged while it was away are missing."


def ios_tool_folder(setting: str, app_data_dir: str) -> str:
    if not ios_supported(sys.platform):
        return ""
    folder, _source = resolve_ios_tool(setting, lambda: managed_ios_dir(app_data_dir))
    return folder if has_ios_tool(folder) else ""


class _Listing(QThread):
    def __init__(self, folder: str, announce: bool):
        super().__init__()
        self.announce = announce
        self.phones: list[Device] | None = None
        self.error = ""
        self._folder = folder
        self._stop = threading.Event()

    def cancel(self) -> None:
        self._stop.set()

    def run(self) -> None:
        folder = self._folder
        try:
            self.phones = run_detached(
                lambda stop, _report: list_ios_devices(folder, stop),
                self._stop,
                grace=_STOP_GRACE_SECONDS,
            )
        except InterruptedError:
            return
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


class IphoneLister(QObject):
    listed = Signal(list, bool)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._listing: _Listing | None = None
        self._next: tuple[str, bool] | None = None

    @property
    def busy(self) -> bool:
        return self._listing is not None

    def refresh(self, folder: str, announce: bool = True) -> None:
        if self._listing is None:
            self._start(folder, announce)
            return
        awaited = self._next[1] if self._next else self._listing.announce
        self._next = (folder, announce or awaited)
        self._listing.cancel()

    def poll(self, folder: str) -> None:
        if self._listing is None:
            self._start(folder, announce=False)

    def close(self) -> None:
        self.blockSignals(True)
        self._next = None
        if self._listing is not None:
            self._listing.cancel()
            self._listing.wait()

    def _start(self, folder: str, announce: bool) -> None:
        if not folder:
            return
        self._listing = _Listing(folder, announce)
        self._listing.finished.connect(self._on_finished)
        self._listing.start()

    def _on_finished(self) -> None:
        listing, self._listing = self._listing, None
        listing.wait()
        if self._next is not None:
            pending, self._next = self._next, None
            self._start(*pending)
        elif listing.phones is not None:
            self.listed.emit(listing.phones, listing.announce)
        elif listing.error:
            _log.warning("Could not list iPhones: %s", listing.error)
            if listing.announce:
                self.failed.emit(listing.error)


def start_iphone_log(capture, sess, serial: str, name: str, folder: str, on_error) -> None:
    reader = IosLogReader(serial, folder)
    reader.process_names.connect(sess.model.merge_process_names)
    capture.attach(
        sess, reader, serial=serial, stream_label=name, track_end=True, on_error=on_error
    )


def streams_iphone(sess) -> bool:
    if sess.want_stream:
        return is_ios_source(sess.reconnect_serial)
    return sess.reader is not None and is_ios_source(sess.serial)


def forget_iphone_names(sess) -> None:
    if is_ios_source(sess.reconnect_serial):
        sess.model.clear_process_names()
        sess.reconnect_serial = None


@dataclass(frozen=True)
class WindowHooks:
    folder: Callable[[], str]
    sessions: Callable[[], list]
    is_active: Callable[[object], bool]
    can_refresh: Callable[[], bool]
    fill_picker: Callable[[bool], None]
    on_started: Callable[[object], None]
    on_stopped: Callable[[object], None]


class IphoneFlow(QObject):
    def __init__(self, devctl, capture, status_bar, hooks: WindowHooks, parent=None):
        super().__init__(parent)
        self._devctl = devctl
        self._capture = capture
        self._status_bar = status_bar
        self._hooks = hooks
        self._held: list[Device] | None = None
        self._looking_text = ""
        self._text_before = ""
        self._keep_text = False
        self.lister = IphoneLister(self)
        self.lister.listed.connect(self._on_listed)
        self.lister.failed.connect(self._on_listing_failed)

    @property
    def busy(self) -> bool:
        return self.lister.busy

    def look(self, adb_failed: bool = False) -> None:
        folder = self._hooks.folder()
        if folder:
            self._say_looking(adb_failed)
        elif self._devctl.iphones:
            self._show([])
        self._refresh(folder, announce=True)

    def show_held(self) -> None:
        if self._held is not None:
            self._show(self._held, keep_choice=True)

    def start(self, sess) -> None:
        sess.model.clear_process_names()
        _log.info("Start requested (iPhone)")
        self._stream(sess)
        name = self._devctl.source_name(sess.reconnect_serial)
        self._status_bar.showMessage(f"Streaming the log of {name}…")

    def on_stream_ended(self, sess) -> None:
        if not is_ios_source(sess.reconnect_serial):
            return
        if sess.reader is not None:
            sess.reader.stop()
        self._refresh(self._hooks.folder(), announce=False)

    def reconnect(self, sess) -> bool:
        if not is_ios_source(sess.reconnect_serial):
            return False
        self.lister.poll(self._hooks.folder())
        return True

    def close(self) -> None:
        self.lister.close()

    def _refresh(self, folder: str, announce: bool) -> None:
        self.lister.refresh(folder, announce)
        if not folder and self._is_looking():
            self._status_bar.showMessage(self._text_before)

    def _say_looking(self, adb_failed: bool) -> None:
        if not self._is_looking():
            self._text_before = self._status_bar.currentMessage()
        self._keep_text = adb_failed
        self._looking_text = f"{self._text_before} {_LOOKING}".strip()
        self._status_bar.showMessage(self._looking_text)

    def _is_looking(self) -> bool:
        return bool(self._looking_text) and self._status_bar.currentMessage() == self._looking_text

    def _show(self, phones: list[Device], *, keep_choice: bool = False) -> None:
        self._held = None
        keep = keep_choice and not self._devctl.awaits_iphone
        changed = phones != self._devctl.iphones
        self._devctl.set_iphones(phones)
        if changed:
            self._hooks.fill_picker(keep)

    def _on_listed(self, phones: list[Device], announced: bool) -> None:
        self._resume(phones)
        found = phones or self._devctl.iphones
        if self._hooks.can_refresh():
            self._show(phones, keep_choice=not announced)
        else:
            self._held = phones
        if not self._is_looking():
            return
        if self._keep_text:
            text = f"{self._text_before} {self._devctl.trust_hint}".strip()
        else:
            text = self._devctl.summary if found else self._text_before
        self._status_bar.showMessage(text)

    def _on_listing_failed(self, msg: str) -> None:
        if self._is_looking() or self._hooks.can_refresh():
            self._status_bar.showMessage(f"Could not list iPhones: {msg}")

    def _resume(self, phones: list[Device]) -> None:
        for sess in self._hooks.sessions():
            waiting = sess.want_stream and sess.reader is None and streams_iphone(sess)
            if not waiting or not is_serial_streamable(phones, sess.reconnect_serial):
                continue
            sess.reconnect_timer.stop()
            self._stream(sess)
            if self._hooks.is_active(sess):
                self._status_bar.showMessage(_BACK)

    def _stream(self, sess) -> None:
        serial = sess.reconnect_serial
        start_iphone_log(
            self._capture,
            sess,
            serial,
            self._devctl.source_name(serial),
            self._hooks.folder(),
            on_error=lambda msg: self._on_failed(sess, msg),
        )
        self._hooks.on_started(sess)

    def _on_failed(self, sess, msg: str) -> None:
        if sess not in self._hooks.sessions() or sess.reader is None:
            return
        sess.want_stream = False
        self._capture.detach_primary(sess)
        self._hooks.on_stopped(sess)
        self._status_bar.showMessage(msg)
