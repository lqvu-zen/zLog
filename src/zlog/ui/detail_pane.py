"""The detail pane under the log: a slim header until there is something to show.

Wraps the read-only text widget as the second pane of the log splitter. Collapsed,
only the header button shows and the log keeps the window's height; expanded, the
text takes over. A height the user dragged is remembered as the splitter's state.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QEvent
from PySide6.QtWidgets import (
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

EXPANDED_HEIGHT = 150
LOG_HEIGHT_BEFORE_LAYOUT = 520


class DetailPane(QWidget):
    def __init__(self, splitter: QSplitter, detail: QPlainTextEdit):
        super().__init__()
        self._splitter = splitter
        self._detail = detail
        self._expanded = True
        self._user_sized = False
        self.header = QPushButton("Details — select a line")
        self.header.setObjectName("detailHeader")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addWidget(detail)
        splitter.addWidget(self)
        splitter.splitterMoved.connect(self._on_splitter_moved)
        self.collapse()

    def is_expanded(self) -> bool:
        return self._expanded

    def collapse(self) -> None:
        self._set_expanded(False)
        self._fit_header()

    def expand(self) -> bool:
        """Show the text; returns whether that changed anything."""
        if self._expanded or self.isHidden():
            return False
        total = sum(self._splitter.sizes())
        self._set_expanded(True)
        self._give_pane(EXPANDED_HEIGHT, total)
        return True

    def state(self) -> str:
        """The splitter state as base64, or "" while the user has never sized it."""
        if not self._user_sized:
            return ""
        return bytes(self._splitter.saveState().toBase64()).decode("ascii")

    def restore(self, text) -> None:
        if not isinstance(text, str) or not text:
            return
        was_expanded = self._expanded
        self._set_expanded(True)
        if self._splitter.restoreState(QByteArray.fromBase64(text.encode("utf-8"))):
            self._user_sized = True
        else:
            self._set_expanded(was_expanded)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.StyleChange, QEvent.FontChange) and not self._expanded:
            self._fit_header()

    def _set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self.header.setVisible(not expanded)
        self._detail.setVisible(expanded)
        vertical = QSizePolicy.Expanding if expanded else QSizePolicy.Fixed
        self.setSizePolicy(QSizePolicy.Expanding, vertical)
        self._splitter.setCollapsible(self._splitter.indexOf(self), expanded)
        self.layout().activate()

    def _fit_header(self) -> None:
        self._give_pane(self.header.sizeHint().height(), sum(self._splitter.sizes()))

    def _give_pane(self, height: int, total: int) -> None:
        log = total - height if total > height else LOG_HEIGHT_BEFORE_LAYOUT
        self._splitter.setSizes([log, height])

    def _on_splitter_moved(self, _pos: int, _index: int) -> None:
        if self._expanded:
            self._user_sized = True
