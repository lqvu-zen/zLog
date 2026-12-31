from __future__ import annotations

import re
import subprocess
import threading
from dataclasses import dataclass

from zlog.core.applog import get_logger
from zlog.core.crash_reports import CrashReport, CrashReportError, CrashReportList

_log = get_logger()

_KINDS = {
    "data_app_crash": "Crash",
    "data_app_native_crash": "Native crash",
    "data_app_anr": "Not responding",
    "system_app_crash": "Crash",
    "system_app_native_crash": "Native crash",
    "system_app_anr": "Not responding",
    "SYSTEM_TOMBSTONE": "Tombstone",
}
_ABI_FOLDERS = {"arm": "armeabi-v7a", "arm64": "arm64-v8a"}
_DUMP_SECONDS = 20
_COMMAND_SECONDS = 30.0
_CLEANUP_SECONDS = 2.0

_SEPARATOR = "=" * 40
_ENTRY_HEADER = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (\S+) \((.*)\)$")
_LOST_CONTENTS = ("contents lost", "no file")
_NO_ENTRIES = "(No entries found.)"
_DUMP_TIMEOUT = re.compile(r"\n?\*\*\* SERVICE '[^'\n]*' DUMP TIMEOUT [^\n]*\s*\Z")
_REFUSAL = "Permission Denial"

_PROCESS = re.compile(r"^Process: *(\S.*?) *$", re.MULTILINE)
_SUBJECT = re.compile(r"^Subject: *(\S.*?) *$", re.MULTILINE)
_TOMBSTONE_NAME = re.compile(r">>> (.+?) <<<")
_SIGNAL = re.compile(r"^(signal \d+ .*?) *$", re.MULTILINE)
_ABI = re.compile(r"^ABI: *'([^'\n]+)'", re.MULTILINE)
_EXCEPTION = re.compile(r"^[\w$]+(?:\.[\w$]+)+(?::.*)?$")

_UNAUTHORIZED = re.compile(r"unauthorized|still authorizing", re.IGNORECASE)
_DISCONNECTED = re.compile(
    r"device '[^'\n]*' not found|device not found|no devices|device offline"
    r"|error: closed|waiting for device",
    re.IGNORECASE,
)

_ADB_MISSING_MESSAGE = "adb was not found. Set its path in Settings → Capture."
_UNAUTHORIZED_MESSAGE = (
    "The phone hasn't allowed this PC. Unlock it, accept the USB debugging prompt, "
    "then press Refresh."
)
_DISCONNECTED_MESSAGE = "The phone is no longer connected. Reconnect it, then press Refresh."
_SLOW_MESSAGE = "The phone took too long to answer. Press Refresh to try again."
_REFUSED_NOTICE = (
    "The phone refused to share its saved crash reports, so only the crash log is shown."
)
_UNREADABLE_NOTICE = (
    "The phone's saved crash reports could not be read, so only the crash log is shown."
)
_NO_LOG_NOTICE = "The crash log could not be read, so only the saved reports are shown."
_NOTHING_BUT_LOG_FAILED_NOTICE = (
    "The phone has no saved crash reports, and its crash log could not be read."
)
_PARTLY_READ_NOTICE = (
    "Some of the phone's saved crash reports could not be read, so this list is incomplete."
)
_INCOMPLETE_NOTICE = "The phone took too long to answer, so this list may be incomplete."
_EMPTY_LOG_ERROR = "The phone would not share its saved crash reports, and its crash log is empty."
_BOTH_FAILED_ERROR = "The phone would not share its saved crash reports or its crash log."
_CANCELLED_MESSAGE = "Reading the crash reports was cancelled."


@dataclass(frozen=True, slots=True)
class _Output:
    stdout: str
    stderr: str
    exit_code: int


class _TimedOut(CrashReportError):
    pass


def parse_dropbox(output: str) -> tuple[list[CrashReport], int]:
    lines = output.replace("\r\n", "\n").split("\n")
    starts = [
        (index, header)
        for index, line in enumerate(lines[:-1])
        if line == _SEPARATOR and (header := _ENTRY_HEADER.match(lines[index + 1]))
    ]
    ends = [index for index, _header in starts[1:]] + [len(lines)]
    reports: list[CrashReport] = []
    lost = 0
    seen: dict[tuple[str, str], int] = {}
    for (start, header), end in zip(starts, ends, strict=False):
        time, tag, details = header.groups()
        if details in _LOST_CONTENTS:
            lost += 1
            continue
        text = "\n".join(lines[start + 2 : end]).strip("\n")
        app, reason, abi = describe_report(tag, text)
        repeat = seen.get((tag, time), 0)
        seen[(tag, time)] = repeat + 1
        reports.append(
            CrashReport(
                id=f"{tag} {time} {repeat}",
                time=time,
                app=app,
                kind=_KINDS.get(tag, tag),
                reason=reason,
                text=text,
                abi=abi,
            )
        )
    return reports, lost


def describe_report(tag: str, text: str) -> tuple[str, str, str]:
    app = _first(_PROCESS, text) or _first(_TOMBSTONE_NAME, text)
    abi = _first(_ABI, text)
    if tag.endswith("_anr"):
        reason = _first(_SUBJECT, text)
    elif tag.endswith("app_crash"):
        reason = _exception_line(text)
    else:
        reason = _first(_SIGNAL, text)
    return app, reason, _ABI_FOLDERS.get(abi, abi)


def _first(pattern: re.Pattern[str], text: str) -> str:
    match = pattern.search(text)
    return match.group(1) if match else ""


def _exception_line(text: str) -> str:
    _headers, _blank, body = text.partition("\n\n")
    lines = [line.strip() for line in (body or text).split("\n") if line.strip()]
    return next((line for line in lines if _EXCEPTION.match(line)), lines[0] if lines else "")


class AdbCrashReportSource:
    empty_message = (
        "No saved crash reports on this phone. Android usually keeps them for about 3 days."
    )

    def __init__(self, serial: str, adb_path: str = "adb"):
        self.device_label = serial
        self._serial = serial
        self._adb_path = adb_path
        self._lock = threading.Lock()
        self._cancelled = False
        self._proc: subprocess.Popen | None = None

    def list_reports(self) -> CrashReportList:
        reports, notices, failure = self._read_dropbox()
        reports.sort(key=lambda report: report.time, reverse=True)
        crash_log = self._read_crash_log()
        if failure and crash_log is None:
            raise CrashReportError(_BOTH_FAILED_ERROR)
        if failure and not crash_log and not reports:
            raise CrashReportError(_EMPTY_LOG_ERROR)
        if failure:
            notices.append(_PARTLY_READ_NOTICE if reports else failure)
        if crash_log is None:
            notices.append(_NO_LOG_NOTICE if reports else _NOTHING_BUT_LOG_FAILED_NOTICE)
        elif crash_log:
            reports.append(
                CrashReport(
                    id="crash-log",
                    time="",
                    app="",
                    kind="Crash log",
                    reason="Recent crash lines from every app",
                    text=crash_log,
                )
            )
        return CrashReportList(tuple(reports), " ".join(dict.fromkeys(notices)))

    def read_report(self, report: CrashReport) -> str:
        return report.text or ""

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            if self._proc is not None:
                self._proc.kill()

    def _read_dropbox(self) -> tuple[list[CrashReport], list[str], str]:
        reports: list[CrashReport] = []
        notices: list[str] = []
        lost = 0
        failure = ""
        for tag in _KINDS:
            try:
                output = self._run(
                    ["shell", "dumpsys", "-t", str(_DUMP_SECONDS), "dropbox", "--print", tag]
                )
            except _TimedOut:
                if not reports:
                    raise
                notices.append(_INCOMPLETE_NOTICE)
                break
            if output.stdout.lstrip().startswith(_REFUSAL):
                failure = _REFUSED_NOTICE
                break
            body, timed_out = _DUMP_TIMEOUT.subn("", output.stdout)
            found, missing = parse_dropbox(body)
            if timed_out:
                notices.append(_INCOMPLETE_NOTICE)
            elif not found and not missing and _NO_ENTRIES not in body:
                _log.warning("Unexpected dropbox output for %s: %s", tag, output.stderr.strip())
                failure = _UNREADABLE_NOTICE
                break
            reports += found
            lost += missing
        if lost:
            notices.append(_lost_notice(lost))
        return reports, notices, failure

    def _read_crash_log(self) -> str | None:
        try:
            output = self._run(["logcat", "-b", "crash", "-d", "-v", "threadtime"])
        except _TimedOut:
            return None
        text = output.stdout.replace("\r\n", "\n").strip("\n")
        if output.exit_code or text.lstrip().startswith((_REFUSAL, "logcat", "Unable to open")):
            _log.warning("Crash log not readable: %s", output.stderr.strip())
            return None
        has_lines = any(
            line.strip() and not line.startswith("--------- ") for line in text.split("\n")
        )
        return text if has_lines else ""

    def _run(self, args: list[str]) -> _Output:
        proc = self._start(args)
        timed_out = False
        try:
            try:
                out, err = proc.communicate(timeout=_COMMAND_SECONDS)
            except subprocess.TimeoutExpired:
                timed_out = True
                out, err = _kill_and_collect(proc)
        finally:
            with self._lock:
                self._proc = None
                cancelled = self._cancelled
        if cancelled:
            raise CrashReportError(_CANCELLED_MESSAGE)
        output = _Output(
            out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), proc.returncode or 0
        )
        if timed_out or output.exit_code:
            _raise_device_failure(output.stderr)
        if timed_out:
            raise _TimedOut(_SLOW_MESSAGE)
        return output

    def _start(self, args: list[str]) -> subprocess.Popen:
        with self._lock:
            if self._cancelled:
                raise CrashReportError(_CANCELLED_MESSAGE)
            try:
                self._proc = subprocess.Popen(
                    [self._adb_path, "-s", self._serial, *args],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except FileNotFoundError as exc:
                raise CrashReportError(_ADB_MISSING_MESSAGE) from exc
            except OSError as exc:
                raise CrashReportError(f"adb could not be started: {exc}") from exc
            return self._proc


def _kill_and_collect(proc: subprocess.Popen) -> tuple[bytes, bytes]:
    proc.kill()
    try:
        return proc.communicate(timeout=_CLEANUP_SECONDS)
    except subprocess.TimeoutExpired:
        return b"", b""


def _raise_device_failure(stderr: str) -> None:
    if _UNAUTHORIZED.search(stderr):
        raise CrashReportError(_UNAUTHORIZED_MESSAGE)
    if _DISCONNECTED.search(stderr):
        raise CrashReportError(_DISCONNECTED_MESSAGE)


def _lost_notice(count: int) -> str:
    if count == 1:
        return "The phone has emptied 1 more report, so this list is incomplete."
    return f"The phone has emptied {count} more reports, so this list is incomplete."
