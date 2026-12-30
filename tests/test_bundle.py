"""Tests for the pure session-bundle serializer. No Qt required."""

import pytest

from zlog.core.bundle import make_bundle, parse_bundle
from zlog.core.models import LogEntry
from zlog.core.session import entries_to_text, text_to_entries


def test_bundle_roundtrips_with_labels():
    text = make_bundle(
        "06-30 12:00:00.000 1 2 I T: hi\n",
        "level:E boom",
        {"T": "#ff0000"},
        {0: "", 2: "crash here"},
    )
    got = parse_bundle(text)
    assert got["log"] == "06-30 12:00:00.000 1 2 I T: hi\n"
    assert got["query"] == "level:E boom"
    assert got["tag_highlights"] == {"T": "#ff0000"}
    assert got["bookmarks"] == {0: "", 2: "crash here"}  # labels survive


def test_parse_bundle_reads_v1_list_of_ints():
    # Old (v1) sessions stored bookmarks as a bare list; they must still open,
    # with each row becoming an unlabeled entry.
    got = parse_bundle('{"log": "x", "bookmarks": [0, 2]}')
    assert got["bookmarks"] == {0: "", 2: ""}


def test_parse_bundle_tolerates_junk():
    got = parse_bundle('{"query": 5, "bookmarks": ["x", 3, true], "tag_highlights": "nope"}')
    assert got["log"] == "" and got["query"] == ""
    assert got["tag_highlights"] == {}
    assert got["bookmarks"] == {3: ""}  # only real ints (not the bool) survive


def test_parse_bundle_bad_json_raises():
    with pytest.raises(ValueError):
        parse_bundle("not json {")


def test_row_without_thread_id_survives_a_bundle():
    row = LogEntry("06-30 12:34:56.789", "1234", "", "I", "app.exe", "hello")
    bundle = parse_bundle(make_bundle(entries_to_text([row]), "", {}, {}))
    assert text_to_entries(bundle["log"]) == [
        LogEntry("06-30 12:34:56.789", "1234", "0", "I", "app.exe", "hello")
    ]
