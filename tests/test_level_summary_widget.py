"""The status-bar level summary: its spoken text, tooltip, size and chips."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QColor

from zlog.core.summary import format_level_summary
from zlog.ui.build import LEVEL_NAMES
from zlog.ui.level_summary_widget import LevelSummaryWidget
from zlog.ui.theme import DARK


@pytest.fixture
def widget(qapp):
    return LevelSummaryWidget(LEVEL_NAMES)


def test_filtered_counts_keep_the_summary_as_text_and_accessible_name(widget):
    counts = {"E": 30, "F": 30, "I": 0}

    widget.set_counts(1200, counts, 60)

    expected = format_level_summary(1200, counts, 60)
    assert widget.text() == expected
    assert widget.accessibleName() == expected
    assert widget.toolTip() == "Fatal 30 · Error 30"


def test_empty_counts_have_no_tooltip(widget):
    widget.set_counts(0, {}, 0)

    assert widget.text() == "0 lines"
    assert widget.accessibleName() == "0 lines"
    assert widget.toolTip() == ""


def test_width_grows_with_each_level(widget):
    widget.set_counts(10, {}, 10)
    bare = widget.sizeHint().width()
    widget.set_counts(10, {"E": 1}, 10)
    one = widget.sizeHint().width()
    widget.set_counts(10, dict.fromkeys(LEVEL_NAMES, 1_000_000), 10)

    assert bare < one < widget.sizeHint().width()
    assert "Fatal 1,000,000" in widget.toolTip()


def test_chips_take_the_theme_level_colors(widget):
    widget.set_theme(DARK.level_text, DARK.base, DARK.text)
    widget.set_counts(2, {"E": 1, "W": 1}, 2)
    widget.resize(widget.sizeHint())
    image = widget.grab().toImage()

    painted = {
        image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())
    }

    assert QColor(DARK.level_text["E"]).name() in painted
    assert QColor(DARK.level_text["W"]).name() in painted
