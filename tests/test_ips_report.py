from __future__ import annotations

import json
from pathlib import Path

import pytest

from zlog.core.ips_report import has_json_body, is_listed, parse_ips, report_type

SAMPLE = Path(__file__).parent / "samples" / "ios" / "report.ips"
NAME = "ExampleWidgetExtension-2026-01-02-030405.ips.synced"
HEADER = '{"app_name":"Shop","bug_type":"309"}'


def sample() -> str:
    return SAMPLE.read_text(encoding="utf-8")


def with_body(**body) -> str:
    return f"{HEADER}\n{json.dumps(body)}"


def test_a_crash_shows_what_crashed_where_and_why_above_the_whole_file():
    raw = sample()
    report = parse_ips(NAME, raw)

    assert report.id == NAME
    assert report.app == "ExampleWidgetExtension"
    assert report.time == "2026-01-02 03:04:05"
    assert report.kind == "Crash"
    assert report.reason == "EXC_CRASH (SIGKILL), RUNNINGBOARD 0xdead10cc"
    assert report.abi == ""
    facts, _heading, rest = report.text.partition("\n\nFull report:\n")
    assert rest == raw
    assert facts.split("\n")[:11] == [
        "App:      ExampleWidgetExtension (com.example.app.widget)",
        "Version:  1.2.3 (1.2.3.4)",
        "Time:     2026-01-02 03:04:05.00 +0700",
        "iPhone:   iPhone15,4, iPhone OS 27.2.1 (24B156)",
        "Reason:   EXC_CRASH (SIGKILL), RUNNINGBOARD 0xdead10cc",
        "",
        "Crashed thread 0 (com.apple.main-thread):",
        "0  libsystem_kernel.dylib  mach_msg2_trap + 8",
        "1  libsystem_kernel.dylib  mach_msg2_internal + 76",
        "2  libsystem_kernel.dylib  mach_msg_overwrite + 424",
        "3  libsystem_kernel.dylib  mach_msg + 24",
    ]


def test_messages_and_the_exception_backtrace_are_shown():
    raw = with_body(
        termination={"reasons": ["Code 1:\n  lock held"]},
        asi={"libsystem_c.dylib": ["abort() called"], "Shop": "not a list"},
        usedImages=[{"name": "Shop"}],
        lastExceptionBacktrace=[{"imageIndex": 0, "imageOffset": 64}],
    )
    assert parse_ips(NAME, raw).text == (
        "App:      Shop\n"
        "Message:  Code 1: lock held\n"
        "          abort() called\n"
        "\n"
        "Exception backtrace:\n"
        "0  Shop + 64\n"
        "\n"
        f"Full report:\n{raw}"
    )


def test_a_long_trace_is_cut_and_says_how_much_is_left():
    frames = [{"imageIndex": 9, "symbol": "run"}] * 32
    raw = with_body(faultingThread=0, threads=[{"name": "worker", "frames": frames}])
    lines = parse_ips(NAME, raw).text.split("\n")
    assert lines[2] == "Crashed thread 0 (worker):"
    assert lines[3] == "0  ?  run"
    assert lines[32] == "29 ?  run"
    assert lines[33] == "… 2 more in the full report"


@pytest.mark.parametrize("index", [7, -1, "0", True, None])
def test_an_image_or_thread_that_is_not_there_is_left_out(index):
    threads = [{"frames": [{"imageIndex": index, "imageOffset": 5}]}]
    images = [{"name": "Shop"}, {"name": "Other"}]
    shown = parse_ips(NAME, with_body(faultingThread=0, threads=threads, usedImages=images)).text
    assert "0  ? + 5\n" in shown
    shown = parse_ips(NAME, with_body(faultingThread=index, threads=threads)).text
    assert "Crashed thread" not in shown


@pytest.mark.parametrize(
    "raw",
    ["", "not json", "[1]\n[2]", "\ufffd\x00\n{cut", "[" * 200_000],
    ids=["empty", "text", "lists", "damaged", "deep"],
)
def test_a_report_with_nothing_readable_is_shown_raw(raw):
    report = parse_ips(NAME, raw)
    assert report.text == raw
    assert (report.app, report.kind, report.reason) == ("ExampleWidgetExtension", "Unknown", "")
    assert report.time == "2026-01-02 03:04:05"


def test_a_text_body_keeps_the_header_facts():
    raw = f"{HEADER}\nIncident Identifier: 0\nException Type: EXC_CRASH\n"
    report = parse_ips("Shop.ips", raw)
    assert report.text == f"App:      Shop\n\nFull report:\n{raw}"
    assert (report.time, report.kind, report.reason) == ("", "Crash", "")


def test_fields_of_the_wrong_type_are_left_out():
    wrong = [7, None, [], {}, "text", True]
    fields = (
        "modelCode exception termination asi threads usedImages "
        "lastExceptionBacktrace faultingThread"
    ).split()
    for value in wrong:
        header = {"app_name": [], "name": 3, "timestamp": value, "bundleID": {}, "bug_type": 309}
        raw = json.dumps(header) + "\n" + json.dumps(dict.fromkeys(fields, value))
        report = parse_ips(NAME, raw)
        assert report.app == "ExampleWidgetExtension"
        assert report.time == "2026-01-02 03:04:05"
        assert report.text.endswith(raw)

    nested = with_body(
        exception={"type": 1, "signal": "SIGKILL"},
        termination={"namespace": "DYLD", "code": "4", "reasons": [1, None]},
        faultingThread=0,
        threads=[{"queue": 5, "frames": [3, {"symbol": [], "imageOffset": "x"}]}],
        usedImages=[4],
    )
    report = parse_ips(NAME, nested)
    assert report.reason == "(SIGKILL), DYLD"
    assert "Crashed thread 0:\n0  ?\n1  ?\n\n" in report.text


def test_a_field_cannot_add_lines_or_break_the_text():
    report = parse_ips(NAME, '{"app_name":"a\\nReason: b\\ud800","bug_type":"309"}\n{}')
    assert report.app == "a Reason: b?"
    assert report.text.startswith("App:      a Reason: b?\n\nFull report:\n")


@pytest.mark.parametrize(
    ("first_line", "listed"),
    [
        ('{"bug_type":"309"}', True),
        ('{"bug_type":"109"}', True),
        ('{"bug_type":"298"}', False),
        ('{"bug_type":"308"}', False),
        ("{}", True),
        ('{"bug_type":"298"', True),
        ("", True),
    ],
)
def test_only_crashes_and_unreadable_reports_are_listed(first_line, listed):
    assert is_listed(report_type(first_line)) is listed


def test_a_cut_off_body_is_told_from_a_whole_one():
    raw = sample()
    assert has_json_body(raw)
    assert not has_json_body(raw[: len(raw) // 2])
    assert not has_json_body(HEADER)
