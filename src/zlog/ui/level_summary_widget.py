"""The status-bar line count, with each level's tally behind its letter chip."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QSizePolicy, QStyle, QWidget

from zlog.core.summary import format_level_summary, format_line_count, level_items
from zlog.ui.theme import SPACING_MD, SPACING_SM


class LevelSummaryWidget(QWidget):
    def __init__(self, level_names: dict[str, str], parent: QWidget | None = None):
        super().__init__(parent)
        self._level_names = level_names
        self._total = 0
        self._visible = 0
        self._counts: dict[str, int] = {}
        self._level_text: dict[str, QColor] = {}
        self._chip_fg = self.palette().color(QPalette.Base)
        self._text_color = self.palette().color(QPalette.WindowText)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.set_counts(0, {}, 0)

    def set_counts(self, total: int, counts: dict[str, int], visible: int) -> None:
        self._total = total
        self._visible = visible
        self._counts = dict(counts)
        self.setAccessibleName(self.text())
        self.setToolTip(
            " · ".join(
                f"{self._level_names[level]} {count:,}"
                for level, count in level_items(self._counts)
            )
        )
        self.updateGeometry()
        self.update()

    def set_theme(self, level_text: dict[str, str], chip_fg: str, text: str) -> None:
        self._level_text = {level: QColor(color) for level, color in level_text.items()}
        self._chip_fg = QColor(chip_fg)
        self._text_color = QColor(text)
        self.update()

    def text(self) -> str:
        return format_level_summary(self._total, self._counts, self._visible)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        width = metrics.horizontalAdvance(format_line_count(self._total, self._visible))
        for _level, count in level_items(self._counts):
            width += SPACING_MD + self._chip_width() + SPACING_SM
            width += metrics.horizontalAdvance(f"{count:,}")
        return QSize(width, metrics.height())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        metrics = self.fontMetrics()
        height = metrics.height()
        top = (self.height() - height) // 2

        def place(left: int, width: int) -> QRect:
            rect = QRect(left, top, width, height)
            return QStyle.visualRect(self.layoutDirection(), self.rect(), rect)

        def words(left: int, text: str) -> int:
            width = metrics.horizontalAdvance(text)
            painter.setPen(self._text_color)
            painter.drawText(place(left, width), int(Qt.AlignCenter), text)
            return left + width

        x = words(0, format_line_count(self._total, self._visible))
        for level, count in level_items(self._counts):
            chip = place(x + SPACING_MD, self._chip_width())
            painter.fillRect(chip, self._level_text.get(level, self._text_color))
            painter.setPen(self._chip_fg)
            painter.drawText(chip, int(Qt.AlignCenter), level)
            x = words(x + SPACING_MD + self._chip_width() + SPACING_SM, f"{count:,}")
        painter.end()

    def _chip_width(self) -> int:
        return 2 * self.fontMetrics().horizontalAdvance("M")
