from __future__ import annotations

import json
import subprocess
import sys
from datetime import timedelta, timezone
from pathlib import Path

import pytest

from zlog.core.ioslog import parse_ios_line, split_rows
from zlog.core.models import LogEntry
from zlog.core.session import entries_to_text, text_to_entries

SAMPLES = Path(__file__).parent / "samples" / "ios" / "log.txt"
BANGKOK = timezone(timedelta(hours=7))
NEW_YORK = timezone(timedelta(hours=-5))


def _sample(number: int) -> str:
    return SAMPLES.read_text(encoding="utf-8").split("\n")[number - 1]


def _line(**changes) -> str:
    data = {
        "pid": 73,
        "timestamp": "2026-12-26T21:32:46.314521+07:00",
        "levelName": "Info",
        "threadId": 9,
        "filename": "/usr/libexec/backboardd",
        "message": "hello",
    }
    data.update(changes)
    return json.dumps({key: value for key, value in data.items() if value is not None})


def _fields(entry: LogEntry) -> tuple[str, ...]:
    return entry.time, entry.pid, entry.level, entry.tag, entry.message


@pytest.mark.parametrize(
    ("number", "time", "pid", "tid", "level", "tag", "process", "message"),
    [
        (
            2,
            "12-26 21:32:46.314",
            "73",
            "1339882",
            "D",
            "com.apple.BackBoard",
            "backboardd",
            "Motion event usagePage:0xFF0C usage:5",
        ),
        (
            5,
            "12-26 21:32:46.322",
            "73",
            "1339705",
            "D",
            "backboardd",
            "backboardd",
            "CBEDRServerDisplayBrightness: display: 0 | target: 121.972328 | max: 1600.000000"
            " | ambient: 163.666672 | boost=1.038849",
        ),
        (
            6,
            "12-26 21:32:46.322",
            "73",
            "1339705",
            "I",
            "backboardd",
            "backboardd",
            "libEDR - EDRServerSetDisplayBrightnessForDisplay: (display: 0, targetBrightness:"
            " 121.972328, maxLuminance: 1600.000000, ambientIlluminance: 163.666672,"
            " brightnessScaler: 1.038849)",
        ),
        (
            19,
            "12-26 21:32:46.482",
            "112",
            "1339967",
            "E",
            "com.apple.defaults",
            "cfprefsd",
            "Couldn't open <private> due to No such file or directory",
        ),
        (
            26,
            "12-26 21:32:46.492",
            "0",
            "1340588",
            "I",
            "kernel",
            "kernel",
            "AppleCS42L77Audio::_enableHawking enable=1, _hawkingEnabled=0"
            " _hasDualChannelHawking()=1",
        ),
        (
            55,
            "12-26 21:33:43.383",
            "87",
            "1341270",
            "F",
            "com.apple.Biome",
            "dasd",
            "publisherWithUser: passed unexpected uid 0",
        ),
    ],
)
def test_sample_lines_are_split_into_fields(number, time, pid, tid, level, tag, process, message):
    assert parse_ios_line(_sample(number)) == (
        LogEntry(time=time, pid=pid, tid=tid, level=level, tag=tag, message=message),
        process,
    )


def test_a_message_with_line_breaks_becomes_one_row_per_line():
    budgets, _ = parse_ios_line(_sample(54))
    rows = split_rows(budgets)
    assert [row.message for row in rows] == [
        "<Notice> Ack from CPMS clientId 7. Budgets: {",
        '    "cpms_ts_100" = 5472;',
        '    "cpms_ts_1000" = 5472;',
        '    "cpms_ts_i" = 5472;',
        "}",
    ]
    assert {(row.time, row.pid, row.tid, row.level, row.tag) for row in rows} == {
        ("12-26 21:33:14.605", "73", "1340762", "I", "com.apple.cpms")
    }
    audio, _ = parse_ios_line(_sample(18))
    assert [row.message for row in split_rows(audio)] == [
        "           AURemoteIO.cpp:1462  AURemoteIO(0x7b250a8040)::SetupConverter: input  bus",
        "  from:  1 ch,      0 Hz, Float32",
        "    to:  2 ch,  16000 Hz, Float32, interleaved",
    ]


@pytest.mark.parametrize("line", ["one\x85two", "one\u2028two", "one\ftwo", ""])
def test_an_unreadable_line_stays_one_row(line):
    assert [row.message for row in split_rows(parse_ios_line(line)[0])] == [line]


def test_blank_lines_and_an_empty_message_stay_rows():
    spaced, _ = parse_ios_line(_line(message="a\n\nb"))
    empty, _ = parse_ios_line(_line(message=""))
    assert [row.message for row in split_rows(spaced)] == ["a", "", "b"]
    assert [row.message for row in split_rows(empty)] == [""]


@pytest.mark.parametrize(
    ("name", "level"),
    [
        ("Debug", "D"),
        ("Info", "I"),
        ("Notice", "I"),
        ("Default", "I"),
        ("Warning", "W"),
        ("Error", "E"),
        ("Fault", "F"),
        ("Critical", "F"),
        ("Alert", "F"),
        ("Emergency", "F"),
        ("UserAction", "I"),
        ("Unknown(9)", "I"),
        (None, "I"),
    ],
)
def test_level_names(name, level):
    assert parse_ios_line(_line(levelName=name))[0].level == level


@pytest.mark.parametrize(
    ("timestamp", "expected"),
    [
        ("2026-12-26T21:32:46+07:00", "12-26 21:32:46.000"),
        ("2026-12-26T21:32:46.9999999+07:00", "12-26 21:32:46.999"),
        ("2026-12-26T21:32:46.123456789+07:00", "12-26 21:32:46.123"),
        ("2026-12-26T21:32:46.5-05:00", "12-26 21:32:46.500"),
        ("2026-12-26T21:32:46", "12-26 21:32:46.000"),
        ("2026-12-26T21:32:46.25Z", "12-27 04:32:46.250"),
        ("2026-12-26T21:32:46.25+00:00", "12-27 04:32:46.250"),
    ],
)
def test_times(timestamp, expected):
    assert parse_ios_line(_line(timestamp=timestamp), BANGKOK)[0].time == expected


def test_a_missing_thread_id_is_zero():
    assert parse_ios_line(_line(threadId=None))[0].tid == "0"


def test_a_line_with_no_subsystem_or_program_has_an_empty_tag():
    entry, process = parse_ios_line(_line(filename=None))
    assert (entry.tag, process) == ("", "")


def test_only_the_tag_is_cleaned():
    entry, process = parse_ios_line(_line(filename="/Apps/My:  App"))
    assert (entry.tag, process) == ("My_ App", "My:  App")


@pytest.mark.parametrize(
    "line",
    [
        "### not JSON at all",
        _line()[:-9],
        "[1, 2]",
        _line(message=None),
        _line(pid="73"),
        _line(pid=True),
        _line(timestamp=5),
        _line(timestamp="yesterday"),
        _line(timestamp="0001-01-01T00:00:00Z"),
    ],
)
def test_a_line_that_cannot_be_read_is_kept_whole(line):
    assert parse_ios_line(line, NEW_YORK) == (
        LogEntry(time="", pid="", tid="", level="", tag="", message=line),
        "",
    )


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            _sample(19),
            [
                (
                    "12-26 21:32:46.482",
                    "112",
                    "E",
                    "com.apple.defaults",
                    "Couldn't open <private> due to No such file or directory",
                )
            ],
        ),
        (
            _line(label={"subsystem": "com.example: net"}, message="  a: b"),
            [("12-26 21:32:46.314", "73", "I", "com.example_ net", "  a: b")],
        ),
        (
            _line(message="one\x85two"),
            [
                ("12-26 21:32:46.314", "73", "I", "backboardd", "one"),
                ("12-26 21:32:46.314", "73", "I", "backboardd", "two"),
            ],
        ),
    ],
)
def test_a_saved_row_reopens_with_its_fields(line, expected):
    rows = split_rows(parse_ios_line(line)[0])
    reopened = text_to_entries(entries_to_text(rows))
    assert [_fields(row) for row in rows] == expected
    assert [_fields(row) for row in reopened] == expected


def test_parsing_loads_no_qt():
    code = "import sys, zlog.core.ioslog; print([m for m in sys.modules if 'PySide6' in m])"
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=True
    )
    assert result.stdout.strip() == "[]"
