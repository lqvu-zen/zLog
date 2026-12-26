"""The Symbols popup: the crash mapping, native symbols and the Symbolicate toggle."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from zlog.ui.theme import SPACING_MD, SPACING_SM


class SymbolsPopup(QFrame):
    loaded_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Popup)
        self.setObjectName("symbolsPopup")
        self.setAttribute(Qt.WA_NoMouseReplay)
        self._anchor = None

        self.mapping_path_edit = _path_field("No mapping.txt loaded", "Loaded mapping")
        self.load_mapping_btn = QPushButton("Load mapping\u2026")
        self.clear_mapping_btn = QPushButton("Remove mapping")
        self.symbols_dir_edit = _path_field("No native symbols loaded", "Loaded native symbols")
        self.load_symbols_btn = QPushButton("Load symbols\u2026")
        self.clear_symbols_btn = QPushButton("Remove symbols")
        self.symbolicate_check = QCheckBox("Symbolicate")
        self.symbolicate_check.setChecked(True)
        self.symbolicate_check.setToolTip(
            "Deobfuscate/symbolicate crash traces using the loaded mapping/symbols"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_MD, SPACING_MD, SPACING_MD, SPACING_MD)
        layout.setSpacing(SPACING_MD)
        for title, field, load, remove in (
            ("Mapping:", self.mapping_path_edit, self.load_mapping_btn, self.clear_mapping_btn),
            (
                "Native symbols:",
                self.symbols_dir_edit,
                self.load_symbols_btn,
                self.clear_symbols_btn,
            ),
        ):
            row = QHBoxLayout()
            row.setSpacing(SPACING_SM)
            row.addWidget(field)
            row.addWidget(load)
            row.addWidget(remove)
            group = QVBoxLayout()
            group.setSpacing(SPACING_SM)
            group.addWidget(QLabel(title))
            group.addLayout(row)
            layout.addLayout(group)
            load.clicked.connect(self.close)
            remove.setEnabled(False)
            field.textChanged.connect(self._on_loaded_text)
        layout.addWidget(self.symbolicate_check)

    def loaded_summary(self) -> str:
        return "\n".join(
            f"{label}: {field.text()}"
            for label, field in (
                ("Mapping", self.mapping_path_edit),
                ("Native symbols", self.symbols_dir_edit),
            )
            if field.text()
        )

    def _on_loaded_text(self) -> None:
        self.clear_mapping_btn.setEnabled(bool(self.mapping_path_edit.text()))
        self.clear_symbols_btn.setEnabled(bool(self.symbols_dir_edit.text()))
        self.loaded_changed.emit(bool(self.loaded_summary()))

    def open_below(self, button) -> None:
        self._anchor = button
        self.adjustSize()
        spot = button.mapToGlobal(QPoint(0, button.height()))
        area = button.screen().availableGeometry()
        x = max(area.left(), min(spot.x(), area.right() - self.width() + 1))
        y = max(area.top(), min(spot.y(), area.bottom() - self.height() + 1))
        self.move(x, y)
        self.show()
        self.load_mapping_btn.setFocus()

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.Cancel):
            self.close()
            if self._anchor is not None:
                self._anchor.setFocus(Qt.PopupFocusReason)
            return
        super().keyPressEvent(event)


def _path_field(placeholder: str, accessible_name: str) -> QLineEdit:
    field = QLineEdit()
    field.setReadOnly(True)
    field.setPlaceholderText(placeholder)
    field.setAccessibleName(accessible_name)
    text_width = field.fontMetrics().horizontalAdvance(placeholder)
    field.setMinimumWidth(text_width + 2 * SPACING_MD)
    return field
