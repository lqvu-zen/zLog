"""A QTableView that reports fold double-clicks and viewport resizes."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QTableView

from zlog.ui.log_model import FOLD_ROLE


class LogTableView(QTableView):
    # Emitted with a source-model row when a stack-trace header is double-clicked.
    fold_toggle_requested = Signal(int)
    # Emitted after the viewport is resized, so wrap mode can re-fit visible rows
    # to the new width (their wrapped height depends on it — see wrap-refit-on-resize.md).
    resized = Signal()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.resized.emit()

    def mouseDoubleClickEvent(self, event) -> None:
        index = self.indexAt(event.position().toPoint())
        if index.isValid() and index.data(FOLD_ROLE):
            model = self.model()
            src = model.mapToSource(index).row() if hasattr(model, "mapToSource") else index.row()
            self.fold_toggle_requested.emit(src)
            return  # don't let the double-click also start a selection/edit
        super().mouseDoubleClickEvent(event)
