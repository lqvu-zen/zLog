from __future__ import annotations

import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent, QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from zlog.core.iostool import (
    APPLE_DEVICES_PAGE,
    GO_IOS_LICENCE,
    GO_IOS_PAGE,
    GO_IOS_SHA256,
    GO_IOS_URL,
    GO_IOS_VERSION,
    IOS_PROGRAM,
    device_service_ready,
    has_ios_tool,
    managed_ios_dir,
    resolve_ios_tool,
)
from zlog.ui.adb_fetcher import ToolFetcher, run_detached
from zlog.ui.theme import SPACING_MD, SPACING_SM

_MIN_WIDTH = 480
_STOP_WAIT_MS = 3000
_MEGABYTE = 1024 * 1024
_LONG_RUN = re.compile(r"\S{40}")

_INSTALLED = f"go-ios {GO_IOS_VERSION} installed."
_CANCELLED = "Download cancelled. Nothing was installed."

_live_jobs: set[QThread] = set()


@dataclass(frozen=True)
class SetupStatus:
    folder: str
    source: str
    tool_ready: bool
    service_ready: bool


def check_setup(setting: str, app_data_dir: str) -> SetupStatus:
    def managed() -> str | None:
        folder = managed_ios_dir(app_data_dir)
        return folder if has_ios_tool(folder) else None

    folder, source = resolve_ios_tool(setting, managed)
    tool_ready = bool(folder) and has_ios_tool(folder)
    return SetupStatus(folder, source, tool_ready, device_service_ready())


class _KeptAlive:
    def _keep_alive(self) -> None:
        self.finished.connect(self._retire)
        _live_jobs.add(self)

    def _retire(self) -> None:
        self.wait()
        QTimer.singleShot(0, partial(_live_jobs.discard, self))


class _SetupCheck(QThread, _KeptAlive):
    checked = Signal(object)

    def __init__(self, setting: str, app_data_dir: str):
        super().__init__()
        self._setting = setting
        self._app_data_dir = app_data_dir
        self._stop = threading.Event()
        self._keep_alive()

    @property
    def cancelled(self) -> bool:
        return self._stop.is_set()

    def cancel(self) -> None:
        self._stop.set()

    def run(self) -> None:
        setting, app_data_dir = self._setting, self._app_data_dir
        try:
            status = run_detached(
                lambda _stop, _report: check_setup(setting, app_data_dir), self._stop
            )
        except InterruptedError:
            return
        if not self.cancelled:
            self.checked.emit(status)


class _GoIosFetcher(ToolFetcher, _KeptAlive):
    def __init__(self, folder: str):
        super().__init__(
            GO_IOS_URL, GO_IOS_SHA256, folder, "go-ios", os.path.join(folder, IOS_PROGRAM)
        )
        self._keep_alive()


def stop_ios_jobs() -> None:
    for job in [job for job in _live_jobs if job.cancelled]:
        job.wait(_STOP_WAIT_MS)


class IosSetupDialog(QDialog):
    def __init__(self, get_setting: Callable[[], str], app_data_dir: str, parent=None):
        super().__init__(parent)
        self._get_setting = get_setting
        self._app_data_dir = app_data_dir
        self._status: SetupStatus | None = None
        self._check: _SetupCheck | None = None
        self._fetcher: _GoIosFetcher | None = None
        self._bytes = (0, 0)
        self._outcome = ""
        self._closed = False
        self._focus_after_check: QWidget | None = None

        self.setWindowTitle("Set up iPhone")
        self.setMinimumWidth(_MIN_WIDTH)
        self._build_widgets()
        self._build_layout()
        self.refresh()
        self.close_btn.setFocus()

    @property
    def is_downloading(self) -> bool:
        return self._fetcher is not None

    def _build_widgets(self) -> None:
        self.intro = _text_label("To read an iPhone, zLog needs both of these on this PC.")
        self.tool_state = _text_label()
        self.tool_about = _text_label(
            f"go-ios {GO_IOS_VERSION}, {GO_IOS_LICENCE} licence. A separate open-source program, "
            "not made by Apple.",
            "hintLabel",
        )
        self.tool_message = _text_label()
        self.tool_message.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.service_state = _text_label()
        self.service_about = _text_label(
            "Install Apple Devices, or open it if it is already installed, then press Refresh.",
            "hintLabel",
        )

        self.download_btn = QPushButton("Download go-ios")
        self.download_btn.clicked.connect(self.download)
        self.progress = QProgressBar()
        self.progress.setObjectName("copyProgress")
        self.progress.setAccessibleName("Download progress")
        self.progress.setTextVisible(False)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_download)
        self.tool_link = _link_button("go-ios on GitHub", self._open_go_ios_page)
        self.service_link = _link_button("Get Apple Devices", self._open_apple_page)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        self.close_btn = QPushButton("Close")
        self.close_btn.setDefault(True)
        self.close_btn.clicked.connect(self.close)

    def _build_layout(self) -> None:
        actions = QHBoxLayout()
        actions.setSpacing(SPACING_SM)
        actions.addWidget(self.download_btn)
        actions.addWidget(self.progress, 1)
        actions.addWidget(self.cancel_btn)
        actions.addStretch()

        tool = QVBoxLayout()
        tool.setSpacing(SPACING_SM)
        tool.addWidget(self.tool_state)
        tool.addLayout(_explained(self.tool_about, self.tool_link))
        tool.addLayout(actions)
        tool.addWidget(self.tool_message)

        service = QVBoxLayout()
        service.setSpacing(SPACING_SM)
        service.addWidget(self.service_state)
        service.addLayout(_explained(self.service_about, self.service_link))

        bottom = QHBoxLayout()
        bottom.setSpacing(SPACING_SM)
        bottom.addStretch()
        bottom.addWidget(self.refresh_btn)
        bottom.addWidget(self.close_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_MD, SPACING_MD, SPACING_MD, SPACING_MD)
        layout.setSpacing(SPACING_MD)
        layout.addWidget(self.intro)
        layout.addLayout(tool)
        layout.addLayout(service)
        layout.addStretch()
        layout.addLayout(bottom)

        order = (
            self.download_btn,
            self.cancel_btn,
            self.tool_link,
            self.service_link,
            self.refresh_btn,
            self.close_btn,
        )
        for before, after in zip(order, order[1:], strict=False):
            self.setTabOrder(before, after)

    def refresh(self) -> None:
        if self._check is not None or self._fetcher is not None or self._closed:
            return
        self._outcome = ""
        if self.focusWidget() is self.refresh_btn:
            self._focus_after_check = self.refresh_btn
        self._start_check()

    def download(self) -> None:
        if not self._can_download():
            return
        self._outcome = ""
        self._bytes = (0, 0)
        fetcher = _GoIosFetcher(managed_ios_dir(self._app_data_dir))
        fetcher.progress.connect(self._on_progress)
        fetcher.done.connect(self._on_installed)
        fetcher.error.connect(self._on_failed)
        fetcher.finished.connect(self._on_fetch_finished)
        self._fetcher = fetcher
        self._update()
        self.cancel_btn.setFocus()
        fetcher.start()

    def cancel_download(self) -> None:
        if self._fetcher is None or self._fetcher.cancelled:
            return
        self._fetcher.cancel()
        self.close_btn.setFocus()
        self._update()

    def reject(self) -> None:
        if self._fetcher is not None:
            self.cancel_download()
            return
        super().reject()

    def done(self, result: int) -> None:
        self._shut_down()
        super().done(result)

    def closeEvent(self, event) -> None:
        self._shut_down()
        super().closeEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit_height()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_height()

    def _shut_down(self) -> None:
        self._closed = True
        check, self._check = self._check, None
        if check is not None:
            check.checked.disconnect(self._on_checked)
            check.cancel()
        fetcher, self._fetcher = self._fetcher, None
        if fetcher is not None:
            fetcher.progress.disconnect(self._on_progress)
            fetcher.done.disconnect(self._on_installed)
            fetcher.error.disconnect(self._on_failed)
            fetcher.finished.disconnect(self._on_fetch_finished)
            fetcher.cancel()

    def _start_check(self) -> None:
        check = _SetupCheck(self._get_setting(), self._app_data_dir)
        check.checked.connect(self._on_checked)
        self._check = check
        self._update()
        check.start()

    def _on_checked(self, status: SetupStatus) -> None:
        if self._closed:
            return
        self._check = None
        self._status = status
        self._update()
        target, self._focus_after_check = self._focus_after_check, None
        if target is not None:
            usable = target.isEnabled() and not target.isHidden()
            (target if usable else self.close_btn).setFocus()

    def _on_progress(self, read: int, total: int) -> None:
        if self._closed:
            return
        self._bytes = (read, total)
        self._update()

    def _on_installed(self, _path: str) -> None:
        self._outcome = _INSTALLED

    def _on_failed(self, message: str) -> None:
        self._outcome = f"{message.rstrip('.')}. Press Download go-ios to try again."

    def _on_fetch_finished(self) -> None:
        if self._closed:
            return
        self._fetcher = None
        self._outcome = self._outcome or _CANCELLED
        self._focus_after_check = self.download_btn
        self._start_check()

    def _can_download(self) -> bool:
        status = self._status
        busy = self._check is not None or self._fetcher is not None or self._closed
        return not busy and status is not None and status.source == "none"

    def _update(self) -> None:
        status, downloading = self._status, self._fetcher is not None
        self.download_btn.setVisible(status is None or not status.tool_ready)
        self.download_btn.setEnabled(self._can_download())
        self.progress.setVisible(downloading)
        self.cancel_btn.setVisible(downloading)
        self.cancel_btn.setEnabled(downloading and not self._fetcher.cancelled)
        self.refresh_btn.setEnabled(self._check is None and not downloading)
        service_ready = status is not None and status.service_ready
        self.service_about.setVisible(not service_ready)
        self.service_link.setVisible(status is not None and not service_ready)

        checking = self._check is not None or status is None
        self._say(self.tool_state, f"go-ios: {_state(checking, status and status.tool_ready)}")
        self._say(self.service_state, f"Apple's device service: {_state(checking, service_ready)}")
        if downloading:
            self._show_download()
        else:
            self._show_message()
        self._fit_height()

    def _show_download(self) -> None:
        if self._fetcher.cancelled:
            self._say(self.tool_message, "Cancelling…")
            return
        read, total = self._bytes
        self.progress.setRange(0, total)
        self.progress.setValue(read)
        if not read:
            self._say(self.tool_message, "Downloading…")
            return
        amount = f"{read / _MEGABYTE:.1f}"
        if total:
            amount += f" of {total / _MEGABYTE:.1f}"
        self.tool_message.setText(f"Downloading: {amount} MB")

    def _show_message(self) -> None:
        status = self._status
        detail = _tool_detail(status) if status is not None and self._check is None else ""
        if self._outcome == _INSTALLED and status is not None and status.source == "managed":
            detail = ""
        self.tool_message.setToolTip(status.folder if detail and status.source == "setting" else "")
        self._say(self.tool_message, "\n".join(part for part in (self._outcome, detail) if part))

    def _say(self, label: QLabel, message: str) -> None:
        shown = _LONG_RUN.sub("\\g<0>\u200b", message)
        label.setHidden(not shown)
        if shown == label.text():
            return
        label.setText(shown)
        if message:
            QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(label, message))

    def _fit_height(self) -> None:
        self.layout().activate()
        self.setMinimumHeight(self.layout().totalHeightForWidth(self.width()))

    def _open_go_ios_page(self) -> None:
        QDesktopServices.openUrl(QUrl(GO_IOS_PAGE))

    def _open_apple_page(self) -> None:
        QDesktopServices.openUrl(QUrl(APPLE_DEVICES_PAGE))


def _text_label(text: str = "", object_name: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.setIndent(0 if object_name else SPACING_SM)
    return label


def _link_button(text: str, slot: Callable[[], None]) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("linkButton")
    button.clicked.connect(slot)
    return button


def _explained(about: QLabel, link: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(SPACING_SM)
    row.addWidget(about, 1)
    row.addWidget(link)
    return row


def _state(checking: bool, ready: bool | None) -> str:
    if checking:
        return "Checking…"
    return "Ready" if ready else "Missing"


def _tool_detail(status: SetupStatus) -> str:
    if status.source == "managed":
        return "Downloaded by zLog."
    if status.source != "setting":
        return ""
    if status.tool_ready:
        return f"{status.folder}, the folder set in Settings → Capture."
    return (
        f"{IOS_PROGRAM} is not in {status.folder}, the folder set in Settings → Capture. "
        "Choose another folder or clear it, then press Refresh."
    )
