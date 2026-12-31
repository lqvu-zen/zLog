from __future__ import annotations

import subprocess
import threading

import pytest

from zlog.adb import crash_reports as cr
from zlog.core.crash_reports import CrashReport, CrashReportError

SEPARATOR = "=" * 40
NOTHING = "Drop box contents: 0 entries\n\n(No entries found.)\n"

JAVA_CRASH = """Process: com.example.shop
PID: 4242
Flags: 0x38a8bf46
Package: com.example.shop v12 (1.2)
Foreground: Yes
Build: google/pixel/pixel:14/AP1A/1:user/release-keys

java.lang.IllegalStateException: Cart is empty
\tat com.example.shop.Cart.checkout(Cart.java:42)
"""

NATIVE_CRASH = """Process: com.example.game
PID: 77
Build: google/pixel/pixel:14/AP1A/1:user/release-keys

*** *** *** *** *** *** *** *** *** *** *** *** *** *** *** ***
ABI: 'arm64'
pid: 77, tid: 80, name: Render  >>> com.example.game <<<
signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0
      #00 pc 0000000000001a2b  /data/app/libnative.so (offset 0x1000)
"""

ANR = """Process: com.example.mail
PID: 99
Package: com.example.mail v3 (3.0)
Subject: Input dispatching timed out (5001ms)
Build: google/pixel/pixel:14/AP1A/1:user/release-keys

CPU usage from 0ms to 5000ms later:
"""

TOMBSTONE = """*** *** *** *** *** *** *** *** *** *** *** *** *** *** *** ***
ABI: 'arm'
pid: 77, tid: 80, name: Render  >>> com.example.game <<<
signal 6 (SIGABRT), code -1 (SI_QUEUE), fault addr --------
"""

CRASH_LOG = """--------- beginning of crash
12-30 10:00:00.000  4242  4242 E AndroidRuntime: FATAL EXCEPTION: main
"""


def entry(time: str, tag: str, body: str) -> str:
    return f"{SEPARATOR}\n{time} {tag} (compressed text, 512 bytes)\n{body}\n"


def dropbox(*entries: str) -> str:
    return f"Drop box contents: {len(entries)} entries\n\n{''.join(entries)}"


class FakeAdb:
    def __init__(self):
        self.replies: dict[str, tuple[str | bytes, str, int]] = {}
        self.default = (NOTHING, "", 0)
        self.commands: list[list[str]] = []
        self.kwargs: list[dict] = []
        self.missing = False
        self.hangs: set[str] = set()
        self.started = threading.Event()

    def reply(self, key: str, stdout: str | bytes = "", stderr: str = "", code: int = 0) -> None:
        self.replies[key] = (stdout, stderr, code)

    def __call__(self, command, **kwargs):
        if self.missing:
            raise FileNotFoundError(command[0])
        self.commands.append(command)
        self.kwargs.append(kwargs)
        key = "crash-log" if "logcat" in command else command[-1]
        fallback = ("", "", 0) if key == "crash-log" else self.default
        return FakeProcess(self, key, self.replies.get(key, fallback))


class FakeProcess:
    def __init__(self, adb: FakeAdb, key: str, reply):
        self._adb = adb
        self._hangs = key in adb.hangs
        self._reply = reply
        self._killed = threading.Event()
        self.returncode = None

    def communicate(self, timeout=None):
        stdout, stderr, code = self._reply
        if self._hangs and not self._killed.is_set():
            self._adb.started.set()
            if not self._killed.wait(timeout):
                raise subprocess.TimeoutExpired("adb", timeout)
        self.returncode = -9 if self._killed.is_set() else code
        return stdout if isinstance(stdout, bytes) else stdout.encode(), stderr.encode()

    def kill(self):
        self._killed.set()


@pytest.fixture
def adb(monkeypatch):
    fake = FakeAdb()
    monkeypatch.setattr(cr.subprocess, "Popen", fake)
    return fake


@pytest.fixture
def source(adb):
    return cr.AdbCrashReportSource("SERIAL1", "/opt/adb")


def test_fetching_lists_every_kind_newest_first(adb, source):
    adb.reply(
        "data_app_crash",
        dropbox(
            entry("2026-12-28 09:00:00", "data_app_crash", JAVA_CRASH),
            entry("2026-12-30 09:00:00", "data_app_crash", JAVA_CRASH),
        ),
    )
    adb.reply(
        "data_app_native_crash",
        dropbox(entry("2026-12-29 09:00:00", "data_app_native_crash", NATIVE_CRASH)),
    )
    adb.reply("system_app_anr", dropbox(entry("2026-12-31 09:00:00", "system_app_anr", ANR)))
    adb.reply(
        "SYSTEM_TOMBSTONE", dropbox(entry("2026-12-27 09:00:00", "SYSTEM_TOMBSTONE", TOMBSTONE))
    )
    adb.reply("crash-log", CRASH_LOG)

    result = source.list_reports()

    assert [(r.time[8:10], r.app, r.kind, r.reason, r.abi) for r in result.reports] == [
        ("31", "com.example.mail", "Not responding", "Input dispatching timed out (5001ms)", ""),
        (
            "30",
            "com.example.shop",
            "Crash",
            "java.lang.IllegalStateException: Cart is empty",
            "",
        ),
        (
            "29",
            "com.example.game",
            "Native crash",
            "signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0",
            "arm64-v8a",
        ),
        (
            "28",
            "com.example.shop",
            "Crash",
            "java.lang.IllegalStateException: Cart is empty",
            "",
        ),
        (
            "27",
            "com.example.game",
            "Tombstone",
            "signal 6 (SIGABRT), code -1 (SI_QUEUE), fault addr --------",
            "armeabi-v7a",
        ),
        ("", "", "Crash log", "Recent crash lines from every app", ""),
    ]
    assert result.notice == ""
    assert source.read_report(result.reports[1]) == JAVA_CRASH.strip("\n")
    assert source.read_report(result.reports[-1]) == CRASH_LOG.strip("\n")


def test_every_command_names_the_phone_and_only_reads(adb, source):
    source.list_reports()

    tags = [
        "data_app_crash",
        "data_app_native_crash",
        "data_app_anr",
        "system_app_crash",
        "system_app_native_crash",
        "system_app_anr",
        "SYSTEM_TOMBSTONE",
    ]
    prefix = ["/opt/adb", "-s", "SERIAL1"]
    assert adb.commands == [
        *[prefix + ["shell", "dumpsys", "-t", "20", "dropbox", "--print", tag] for tag in tags],
        prefix + ["logcat", "-b", "crash", "-d", "-v", "threadtime"],
    ]
    assert not any(kwargs.get("shell") for kwargs in adb.kwargs)


def test_a_line_of_equals_signs_inside_a_report_does_not_split_it():
    body = (
        f"Process: com.example.shop\n\na.B: x\n{SEPARATOR}\nnot a header\n{SEPARATOR}{SEPARATOR}\n"
    )
    reports, lost = cr.parse_dropbox(dropbox(entry("2026-12-30 09:00:00", "data_app_crash", body)))
    assert len(reports) == 1
    assert lost == 0
    assert reports[0].text == body.strip("\n")


def test_windows_line_endings_and_repeated_times_are_handled():
    output = dropbox(*[entry("2026-12-30 09:00:00", "data_app_crash", JAVA_CRASH)] * 2)
    reports, _lost = cr.parse_dropbox(output.replace("\n", "\r\n"))
    assert len({report.id for report in reports}) == 2
    assert "\r" not in reports[0].text


def test_a_crash_that_quotes_a_permission_denial_is_not_a_refusal(adb, source):
    body = "Process: a.b\n\njava.lang.SecurityException: Permission Denial: not exported\n"
    adb.reply("data_app_crash", dropbox(entry("2026-12-30 09:00:00", "data_app_crash", body)))
    result = source.list_reports()
    assert result.reports[0].reason.startswith("java.lang.SecurityException")
    assert result.notice == ""


def test_no_reports_is_an_empty_list_and_not_an_error(adb, source):
    adb.reply("crash-log", "--------- beginning of crash\n")
    result = source.list_reports()
    assert result.reports == ()
    assert result.notice == ""


@pytest.mark.parametrize(
    ("stderr", "expected"),
    [
        ("adb: device 'SERIAL1' not found\n", "no longer connected"),
        ("error: device offline\n", "no longer connected"),
        ("error: no devices/emulators found\n", "no longer connected"),
        ("adb.exe: device unauthorized.\nThis adb server's keys are not set\n", "hasn't allowed"),
        ("error: device still authorizing\n", "hasn't allowed"),
    ],
)
def test_a_phone_that_cannot_be_reached_says_why_and_stops(adb, source, stderr, expected):
    adb.default = ("", stderr, 1)
    with pytest.raises(CrashReportError, match=expected):
        source.list_reports()
    assert len(adb.commands) == 1


def test_missing_adb_points_to_the_setting(adb, source):
    adb.missing = True
    with pytest.raises(CrashReportError, match="adb was not found"):
        source.list_reports()


def test_a_refused_read_falls_back_to_the_crash_log(adb, source):
    adb.default = ("Permission Denial: can't dump DropBoxManagerService from pid=1\n", "", 0)
    adb.reply("crash-log", CRASH_LOG)
    result = source.list_reports()
    assert [report.kind for report in result.reports] == ["Crash log"]
    assert result.notice == (
        "The phone refused to share its saved crash reports, so only the crash log is shown."
    )
    assert len(adb.commands) == 2


def test_unexpected_output_is_reported_and_not_taken_for_no_reports(adb, source):
    adb.default = ("", "Can't find service: dropbox\n", 0)
    adb.reply("crash-log", CRASH_LOG)
    assert "could not be read" in source.list_reports().notice


@pytest.mark.parametrize(
    "crash_log",
    [("", "logcat: Permission denied\n", 1), ("", "", 0)],
    ids=["refused", "empty"],
)
def test_a_refused_read_with_no_crash_log_is_an_error(adb, source, crash_log):
    adb.default = ("Permission Denial: can't dump DropBoxManagerService\n", "", 0)
    adb.reply("crash-log", *crash_log)
    with pytest.raises(CrashReportError, match="would not share"):
        source.list_reports()


def test_an_unreadable_crash_log_keeps_the_saved_reports(adb, source):
    adb.reply("data_app_anr", dropbox(entry("2026-12-31 09:00:00", "data_app_anr", ANR)))
    adb.reply("crash-log", "", "logcat: Permission denied\n", 1)
    result = source.list_reports()
    assert len(result.reports) == 1
    assert "only the saved reports are shown" in result.notice


def test_emptied_entries_are_counted_in_a_notice(adb, source):
    lost = (
        f"{SEPARATOR}\n2026-12-30 09:00:00 data_app_crash (contents lost)\n"
        f"{SEPARATOR}\n2026-12-30 09:01:00 data_app_crash (no file)\n"
    )
    good = entry("2026-12-30 09:02:00", "data_app_crash", JAVA_CRASH)
    adb.reply("data_app_crash", dropbox(lost, good))
    result = source.list_reports()
    assert len(result.reports) == 1
    assert "emptied 2 more reports" in result.notice


def test_a_dump_timeout_keeps_what_was_read_and_says_so(adb, source):
    adb.reply(
        "data_app_crash",
        dropbox(entry("2026-12-30 09:02:00", "data_app_crash", JAVA_CRASH))
        + "\n*** SERVICE 'dropbox' DUMP TIMEOUT (20000ms) EXPIRED ***\n\n",
    )
    result = source.list_reports()
    assert "may be incomplete" in result.notice
    assert "DUMP TIMEOUT" not in result.reports[0].text


def test_a_hung_command_is_killed_and_reported(adb, source, monkeypatch):
    monkeypatch.setattr(cr, "_COMMAND_SECONDS", 0.01)
    adb.hangs.add("data_app_crash")
    with pytest.raises(CrashReportError, match="took too long"):
        source.list_reports()
    assert len(adb.commands) == 1


def test_a_phone_unplugged_before_the_crash_log_is_reported(adb, source, monkeypatch):
    monkeypatch.setattr(cr, "_COMMAND_SECONDS", 0.01)
    adb.hangs.add("crash-log")
    adb.reply("crash-log", "", "- waiting for device -\n")
    with pytest.raises(CrashReportError, match="no longer connected"):
        source.list_reports()


def test_cancel_kills_the_running_command_and_starts_no_other(adb, source):
    adb.hangs.add("data_app_native_crash")
    raised: list[Exception] = []

    def fetch():
        try:
            source.list_reports()
        except CrashReportError as exc:
            raised.append(exc)

    worker = threading.Thread(target=fetch, daemon=True)
    worker.start()
    assert adb.started.wait(5)
    source.cancel()
    worker.join(5)

    assert not worker.is_alive()
    assert len(raised) == 1
    assert len(adb.commands) == 2
    with pytest.raises(CrashReportError):
        source.list_reports()
    assert len(adb.commands) == 2


def test_non_ascii_and_invalid_bytes_survive(adb, source):
    body = "Process: com.example.shop\n\njava.lang.Error: Giỏ hàng trống سلة\n".encode()
    head = dropbox(entry("2026-12-30 09:00:00", "data_app_crash", "BODY")).encode()
    adb.reply("data_app_crash", head.replace(b"BODY", body + b"\xff\xfe tail"))
    report = source.list_reports().reports[0]
    assert report.reason == "java.lang.Error: Giỏ hàng trống سلة"
    assert report.text.endswith("\ufffd\ufffd tail")


def test_a_report_without_the_usual_headers_still_has_a_reason():
    assert cr.describe_report("data_app_crash", "something odd") == ("", "something odd", "")
    assert cr.describe_report("data_app_crash", "") == ("", "", "")


def test_the_source_keeps_text_for_reports_it_already_read(source):
    report = CrashReport("1", "", "", "Crash", "", text="body")
    assert source.read_report(report) == "body"
