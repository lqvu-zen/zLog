"""What the log view says when it has no rows to show, and what to do about it.

`empty_message` picks the text and the offered actions for a state; `EmptyState`
puts them over the table's viewport, the actions as link buttons.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from zlog.core.tabtitle import DISCONNECTED, PAUSED, STREAMING
from zlog.ui.theme import SPACING_MD

GET_ADB = "get_adb"
CAPTURE_PC = "capture_pc"
OPEN_LOG = "open_log"


@dataclass(frozen=True)
class EmptyMessage:
    text: str
    actions: tuple[str, ...] = ()


def empty_message(
    rows: int,
    visible: int,
    tab_state: str,
    adb_missing: bool,
    can_capture_pc: bool,
    has_iphone: bool = False,
) -> EmptyMessage | None:
    if rows and visible:
        return None
    if rows:
        return EmptyMessage("No lines match the current filters.")
    if tab_state in (STREAMING, PAUSED):
        return EmptyMessage("Capturing. New lines will appear here.")
    if tab_state == DISCONNECTED:
        return EmptyMessage("Device disconnected. Waiting for it to come back.")
    if adb_missing and not has_iphone:
        capture = (CAPTURE_PC,) if can_capture_pc else ()
        return EmptyMessage("adb not found.", (GET_ADB, *capture, OPEN_LOG))
    return EmptyMessage(
        "No logs yet — pick a device and press Start,\nor open a saved log (File → Open)."
    )


class EmptyState(QWidget):
    def __init__(
        self,
        viewport: QWidget,
        on_get_adb: Callable[[], None],
        on_capture_pc: Callable[[], None],
        on_open_log: Callable[[], None],
    ):
        super().__init__(viewport)
        self._message: EmptyMessage | None = None
        self.setFont(QApplication.font())

        self.label = QLabel()
        self.label.setObjectName("hintLabel")
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignCenter)

        self.buttons: dict[str, QPushButton] = {}
        row = QHBoxLayout()
        row.setSpacing(SPACING_MD)
        row.addStretch()
        for action, text, slot in (
            (GET_ADB, "Get adb…", on_get_adb),
            (CAPTURE_PC, "Capture this PC", on_capture_pc),
            (OPEN_LOG, "Open a log…", on_open_log),
        ):
            button = QPushButton(text)
            button.setObjectName("linkButton")
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, run=slot: run())
            row.addWidget(button)
            self.buttons[action] = button
        row.addStretch()

        column = QVBoxLayout(self)
        column.setContentsMargins(SPACING_MD, SPACING_MD, SPACING_MD, SPACING_MD)
        column.setSpacing(SPACING_MD)
        column.addStretch()
        column.addWidget(self.label)
        column.addLayout(row)
        column.addStretch()

        fill = QVBoxLayout(viewport)
        fill.setContentsMargins(0, 0, 0, 0)
        fill.addWidget(self)
        self.hide()

    def message(self) -> EmptyMessage | None:
        return self._message

    def show_message(self, message: EmptyMessage | None) -> None:
        if message == self._message:
            return
        self._message = message
        if message is None:
            self.hide()
            return
        self.label.setText(message.text)
        for action, button in self.buttons.items():
            button.setVisible(action in message.actions)
        self.show()
