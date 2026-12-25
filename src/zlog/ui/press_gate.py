"""Holds back work that moves a widget's contents while the mouse is pressed on it.

Resizing or scrolling a view between press and release turns a click into a drag,
because the rows move under a still cursor. The gate runs the work at once when no
button is down, and otherwise just after the widget has handled the release, or
once a second click can no longer come if the caller spares the double-click.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QWidget

_PRESSES = (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick)
_RELEASE_NEVER_ARRIVES = (QEvent.ContextMenu, QEvent.WindowDeactivate, QEvent.Hide)


class PressGate(QObject):
    def __init__(self, widget: QWidget):
        super().__init__(widget)
        self._pressed = False
        self._pending: Callable[[], None] | None = None
        self._spare_double_click = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._run_pending)
        widget.installEventFilter(self)

    def run(self, action: Callable[[], None], *, spare_double_click: bool = False) -> None:
        self._drop_pending()
        if self._pressed:
            self._pending = action
            self._spare_double_click = spare_double_click
        else:
            action()

    def eventFilter(self, _widget, event) -> bool:
        kind = event.type()
        if kind in _PRESSES:
            self._pressed = True
            self._timer.stop()
            if kind == QEvent.MouseButtonDblClick and self._spare_double_click:
                self._drop_pending()
        elif kind == QEvent.MouseButtonRelease:
            if event.buttons() == Qt.NoButton:
                self._open()
        elif kind in _RELEASE_NEVER_ARRIVES:
            self._open()
        return False

    def _open(self) -> None:
        self._pressed = False
        if self._pending is not None:
            self._timer.start(QApplication.doubleClickInterval() if self._spare_double_click else 0)

    def _drop_pending(self) -> None:
        self._timer.stop()
        self._pending = None
        self._spare_double_click = False

    def _run_pending(self) -> None:
        if self._pressed or self._pending is None:
            return
        action = self._pending
        self._drop_pending()
        action()
