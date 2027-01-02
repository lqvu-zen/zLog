from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import pytest

from zlog.core.crash_reports import CrashReportError
from zlog.ios import crash_reports, tool
from zlog.ios.crash_reports import IosCrashReportSource

PYTHON = getattr(sys, "_base_executable", None) or sys.executable
UDID = "00008120-00AA11BB22CC"
NOT_PAIRED = "could not retrieve PairRecord with error: ReadPair failed, is the device paired?"
PHONE = """
import json, pathlib, sys, time

def fail(msg, err=""):
    sys.stderr.write(json.dumps({"level": "WARN", "msg": "go-ios agent is not running."}) + "\\n")
    sys.stderr.write(json.dumps({"level": "ERROR", "msg": msg, "err": err}) + "\\n")
    sys.exit(1)

listing = sys.argv[2] == "ls"

def put(name, content):
    (pathlib.Path(sys.argv[4]) / name).write_bytes(content.encode())

"""


def header(app, bug_type="309", second="05"):
    return json.dumps(
        {"app_name": app, "bug_type": bug_type, "timestamp": f"2026-01-02 03:04:{second}.00 +0700"}
    )


def crash(app, second="05"):
    return header(app, second=second) + '\n{"exception": {"type": "EXC_CRASH"}}\n'


def other(app):
    return header(app, "298") + "\n{}\n"


@pytest.fixture
def phone(tmp_path, monkeypatch):
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    launch = subprocess.Popen
    box = SimpleNamespace(commands=[], children=[], script="", temp=temp, root=tmp_path)

    def start(command, **options):
        box.commands.append(command)
        child = launch([PYTHON, "-I", "-S", "-c", PHONE + box.script, *command[1:]], **options)
        box.children.append(child)
        return child

    def holds(files, names=None, after="", answer=None):
        listed = answer or json.dumps({"files": list(files) if names is None else names})
        copied = {name.split("/")[-1]: content for name, content in files.items()}
        box.script = (
            f"if listing:\n    print({listed!r})\n    sys.exit(0)\n"
            f"for name, content in {copied!r}.items(): put(name, content)\n{after}\n"
        )
        return IosCrashReportSource(f"ios:{UDID}", "Lan", "tools")

    monkeypatch.setattr(tool.subprocess, "Popen", start)
    box.holds = holds
    yield box
    for child in box.children:
        if child.poll() is None:
            child.kill()
            child.wait(20)
    assert list(temp.iterdir()) == []
    for command in box.commands:
        assert command[1:3] in (["crash", "ls"], ["crash", "cp"])
        assert command[3] == "*.ips*"
        assert command[-1] == f"--udid={UDID}"
        assert len(command) == (5 if command[2] == "ls" else 6)


def asked(phone):
    return [command[2] for command in phone.commands]


def test_reports_are_listed_newest_first_and_open_without_the_phone(phone):
    source = phone.holds(
        {
            "Old-2026-01-02-030405.ips.synced": crash("Old", "05"),
            "Retired/New-2026-01-02-030409.ips.synced": crash("New", "09"),
        }
    )
    result = source.list_reports()

    assert (source.device_label, result.notice) == ("Lan", "")
    assert [(r.app, r.time, r.kind, r.reason) for r in result.reports] == [
        ("New", "2026-01-02 03:04:09", "Crash", "EXC_CRASH"),
        ("Old", "2026-01-02 03:04:05", "Crash", "EXC_CRASH"),
    ]
    assert source.read_report(result.reports[1]).endswith(crash("Old", "05"))
    assert asked(phone) == ["ls", "cp"]


def test_a_report_in_two_folders_is_listed_once(phone):
    source = phone.holds(
        {"A.ips.synced": crash("A")}, names=["A.ips.synced", "Retired/A.ips.synced"]
    )
    assert [r.app for r in source.list_reports().reports] == ["A"]


@pytest.mark.parametrize("files", ["null", "[]"])
def test_a_phone_without_reports_copies_nothing(phone, files):
    source = phone.holds({}, answer=f'{{"files": {files}, "length": 0}}')
    result = source.list_reports()

    assert (result.reports, result.notice) == ((), "")
    assert source.empty_message == "No crash reports saved on this iPhone."
    assert asked(phone) == ["ls"]


@pytest.mark.parametrize("answer", ["panic", "[]", "{}", '{"files": "a"}', '{"files": [7]}'])
def test_a_listing_that_cannot_be_read_is_an_error(phone, answer):
    with pytest.raises(CrashReportError, match="could not read the answer from go-ios. Check"):
        phone.holds({}, answer=answer).list_reports()
    assert asked(phone) == ["ls"]


def test_reports_of_other_types_are_counted(phone):
    others = {"J.ips.synced": other("J"), "Analytics.ips.ca.synced": "not a report"}
    result = phone.holds(others).list_reports()
    assert result.reports == ()
    assert result.notice == (
        "No crash reports on this iPhone. 2 reports of other types are not listed."
    )

    result = phone.holds({"A.ips": crash("A"), "J.ips.synced": other("J")}).list_reports()
    assert [r.app for r in result.reports] == ["A"]
    assert result.notice == "1 report of another type is not listed."


def test_an_untrusted_phone_says_to_tap_trust(phone):
    source = phone.holds({})
    phone.script = f"fail('failed listing crash reports', {NOT_PAIRED!r})"
    with pytest.raises(CrashReportError) as caught:
        source.list_reports()
    assert str(caught.value) == (
        "This iPhone doesn't trust this PC yet. Unlock it, tap Trust, then press Refresh."
    )


def test_a_phone_unplugged_midway_keeps_the_whole_reports(phone):
    files = {"A.ips.synced": crash("A"), "B.ips.synced": crash("B")[:-10]}
    result = phone.holds(files, after="fail('copy failed', 'EOF')").list_reports()

    assert [r.app for r in result.reports] == ["A"]
    assert result.notice == "Some reports could not be copied. Press Refresh to try again."


def test_an_early_stop_never_says_there_are_no_crashes(phone):
    files = {"J.ips.synced": other("J"), "B.ips.synced": crash("B")[:-10]}
    result = phone.holds(files, after="fail('copy failed', 'EOF')").list_reports()

    assert result.reports == ()
    assert result.notice == (
        "Some reports could not be copied. Press Refresh to try again. "
        "1 report of another type is not listed."
    )


@pytest.mark.parametrize("files", [{}, {"B.ips.synced": crash("B")[:-10]}])
def test_a_phone_unplugged_before_a_whole_report_is_an_error(phone, files):
    source = phone.holds(files, names=["B.ips.synced"], after="fail('copy failed', 'EOF')")
    with pytest.raises(CrashReportError) as caught:
        source.list_reports()
    assert str(caught.value) == (
        "The iPhone's crash reports could not be read: copy failed: EOF. "
        "Check the cable, then press Refresh."
    )


@pytest.mark.parametrize("written", [UDID, UDID.lower(), UDID.replace("-", "")])
def test_an_error_that_names_the_phone_is_shown_and_logged_without_its_id(
    phone, monkeypatch, written
):
    lines = []
    log = SimpleNamespace(warning=lambda text, *args: lines.append(text % args))
    monkeypatch.setattr(crash_reports, "_log", log)
    cause = f"Device '{written}' not found. Is it attached to the machine?"
    failing = f"fail('Device not found: {written}', {cause!r})"
    masked = "Device not found: iPhone: Device 'iPhone' not found. Is it attached to the machine?"
    source = phone.holds({"A.ips": crash("A")}, after=failing)
    result = source.list_reports()

    assert result.notice == "Some reports could not be copied. Press Refresh to try again."
    assert lines == [f"Copying crash reports from an iPhone stopped early: {masked}"]

    phone.script = failing
    with pytest.raises(CrashReportError) as caught:
        source.list_reports()
    assert str(caught.value) == (
        f"The iPhone's crash reports could not be read: {masked} "
        "Check the cable, then press Refresh."
    )


def test_a_copy_that_gives_nothing_is_not_an_empty_phone(phone):
    with pytest.raises(CrashReportError, match="go-ios copied nothing"):
        phone.holds({}, names=["A.ips.synced"]).list_reports()


def test_a_report_that_is_not_json_is_shown_raw(phone):
    raw = "damaged\n  {not json"
    result = phone.holds({"Shop-2026-01-02-030405.ips.synced": raw}).list_reports()
    [report] = result.reports

    assert (report.app, report.kind, report.text) == ("Shop", "Unknown", raw)
    assert result.notice == ""


@pytest.mark.parametrize(
    "name",
    [
        "../x.ips",
        "Retired/../../x.ips",
        "..\\x.ips",
        "Retired/..\\x.ips",
        "C:\\x.ips",
        "C:/x.ips",
        "/x.ips",
        "a//x.ips",
        "./x.ips",
        "",
    ],
)
def test_a_name_outside_the_folder_is_refused_and_nothing_is_copied(phone, name):
    before = sorted(phone.root.rglob("*"))
    source = phone.holds({"A.ips": crash("A")}, names=["A.ips", name])
    with pytest.raises(CrashReportError) as caught:
        source.list_reports()

    assert str(caught.value) == (
        "The iPhone listed a report name that zLog won't copy, so nothing was copied."
    )
    assert asked(phone) == ["ls"]
    assert sorted(phone.root.rglob("*")) == before


def test_only_plain_files_of_the_folder_are_read(phone):
    after = "(pathlib.Path(sys.argv[4]) / 'folder.ips').mkdir()"
    result = phone.holds({"A.ips": crash("A")}, after=after).list_reports()
    assert [r.app for r in result.reports] == ["A"]


def test_closing_ends_a_go_ios_that_hangs(phone):
    source = phone.holds({"A.ips": crash("A")}, after="time.sleep(120)")
    errors = []

    def read():
        try:
            source.list_reports()
        except CrashReportError as exc:
            errors.append(str(exc))

    reader = threading.Thread(target=read)
    reader.start()
    deadline = time.monotonic() + 20
    while not list(phone.temp.glob("zlog-crash-*/A.ips")):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    begun = time.monotonic()
    source.cancel()
    reader.join(20)

    assert time.monotonic() - begun < 4
    assert errors == ["Reading the crash reports was cancelled."]
    assert [child.poll() is None for child in phone.children] == [False, False]


@pytest.mark.parametrize(
    ("limit", "ends"), [("_CRASH_LIST_TIMEOUT", 1), ("_CRASH_COPY_TIMEOUT", 2)]
)
def test_a_phone_that_never_answers_is_given_up(phone, monkeypatch, limit, ends):
    monkeypatch.setattr(tool, limit, 0.5)
    source = phone.holds({}, names=["A.ips"], after="time.sleep(120)")
    if ends == 1:
        phone.script = "time.sleep(120)"
    with pytest.raises(CrashReportError) as caught:
        source.list_reports()

    assert str(caught.value) == (
        "The iPhone took too long to answer. Check the cable, then press Refresh."
    )
    assert [child.poll() is None for child in phone.children] == [False] * ends


def test_without_go_ios_the_error_says_where_to_get_it():
    with pytest.raises(CrashReportError) as caught:
        IosCrashReportSource(f"ios:{UDID}", "Lan", "").list_reports()
    assert str(caught.value) == "Could not find go-ios. Use File → Set up iPhone… to get it."


def test_a_temporary_folder_that_cannot_be_made_says_so(phone, monkeypatch):
    def refuse(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")

    source = phone.holds({"A.ips": crash("A")})
    monkeypatch.setattr(tempfile, "TemporaryDirectory", refuse)
    with pytest.raises(CrashReportError, match="copied to this PC: Permission denied."):
        source.list_reports()
    assert asked(phone) == ["ls"]
