import pytest

from zlog.core.contrast import ratio


def test_black_on_white_is_the_maximum():
    assert ratio("#000000", "#ffffff") == pytest.approx(21.0)


def test_known_grey_on_white():
    assert ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


def test_order_does_not_matter():
    assert ratio("#ffffff", "#777777") == ratio("#777777", "#ffffff")


def test_short_hex_equals_long_hex():
    assert ratio("#fff", "#2b6cdb") == ratio("#ffffff", "#2b6cdb")
