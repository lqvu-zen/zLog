"""Tests for session save/load serialization. No Qt, no IO, no display."""

from zlog.core.models import LogEntry
from zlog.core.session import entries_to_text, text_to_entries


def test_round_trip_parsed_entries():
    entries = [
        LogEntry("06-30 12:34:56.789", "1234", "5678", "I", "ActivityManager", "Start proc"),
        LogEntry("06-30 12:34:56.800", "1234", "5679", "E", "AndroidRuntime", "FATAL: boom"),
    ]
    assert text_to_entries(entries_to_text(entries)) == entries


def test_unparsed_line_round_trips():
    banner = LogEntry("", "", "", "", "", "--------- beginning of main")
    assert text_to_entries(entries_to_text([banner])) == [banner]


def test_message_with_colons_round_trips():
    entry = LogEntry("06-30 12:00:00.000", "1", "1", "W", "Tag", "a: b: c")
    assert text_to_entries(entries_to_text([entry])) == [entry]


def test_empty():
    assert entries_to_text([]) == ""
    assert text_to_entries("") == []


def test_line_shape():
    entry = LogEntry("06-30 12:34:56.789", "1234", "5678", "I", "Tag", "msg")
    assert entries_to_text([entry]).rstrip("\n") == "06-30 12:34:56.789 1234 5678 I Tag: msg"


def test_row_without_thread_id_reopens_with_its_fields():
    row = LogEntry("06-30 12:34:56.789", "1234", "", "I", "app.exe", "hello")
    text = entries_to_text([row])
    assert text == "06-30 12:34:56.789 1234 0 I app.exe: hello\n"
    assert text_to_entries(text) == [
        LogEntry("06-30 12:34:56.789", "1234", "0", "I", "app.exe", "hello")
    ]


def test_row_without_pid_or_thread_id_reopens_with_its_fields():
    row = LogEntry("06-30 12:34:56.789", "", "", "W", "Provider", "hello")
    assert text_to_entries(entries_to_text([row])) == [
        LogEntry("06-30 12:34:56.789", "0", "0", "W", "Provider", "hello")
    ]
