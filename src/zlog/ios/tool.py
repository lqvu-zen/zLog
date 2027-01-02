from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass

from zlog.core.applog import get_logger
from zlog.core.devices import IOS_PREFIX, Device
from zlog.core.iostool import IOS_PROGRAM

_log = get_logger()

_UDID = re.compile(r"[A-Za-z0-9-]+")
_UDID_FLAG = re.compile(f"--udid={_UDID.pattern}")
_DROP_MESSAGE = "failed reading os_trace entry"
_DROP_CAUSE = "failed to read"
_UNTRUSTED_CAUSES = ("PairRecord", "InvalidHostID")
_LIST_TIMEOUT = 5.0
_CRASH_LIST_TIMEOUT = 30.0
_CRASH_COPY_TIMEOUT = 120.0
_CRASH_PATTERN = "*.ips*"
_COLLECT_POLL = 0.05
_KILL_TIMEOUT = 2.0


class UntrustedPhone(RuntimeError):
    pass


@dataclass(frozen=True)
class Failure:
    message: str
    dropped: bool


@dataclass(frozen=True)
class _Answer:
    code: int
    output: str
    errors: str

    @property
    def problem(self) -> str:
        failure = read_failure(self.errors.splitlines())
        if failure:
            return failure.message
        return f"go-ios stopped with exit code {self.code}."


def log_command(tool_dir: str, serial: str) -> list[str]:
    udid = serial.removeprefix(IOS_PREFIX)
    return [os.path.join(tool_dir, IOS_PROGRAM), "ostrace", f"--udid={udid}"]


def start(command: list[str]) -> subprocess.Popen[str]:
    if not _is_allowed(command[1:]):
        raise ValueError(f"zLog does not run this go-ios command: {' '.join(command[1:])}")
    if not os.path.dirname(command[0]):
        raise FileNotFoundError("no go-ios folder is set")
    return subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def read_failure(lines: Iterable[str]) -> Failure | None:
    failure = None
    for line in lines:
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if not isinstance(data, dict) or data.get("level") != "ERROR":
            continue
        msg, err = str(data.get("msg") or ""), str(data.get("err") or "")
        failure = Failure(
            message=": ".join(part for part in (msg, err) if part) or line.strip(),
            dropped=msg == _DROP_MESSAGE and _DROP_CAUSE in err,
        )
    return failure


def list_ios_devices(tool_dir: str, stop: threading.Event | None = None) -> list[Device]:
    program = os.path.join(tool_dir, IOS_PROGRAM)
    deadline = time.monotonic() + _LIST_TIMEOUT
    stop = stop or threading.Event()
    [listing] = _collect([[program, "list"]], deadline, stop)
    if listing is None:
        raise TimeoutError(f"go-ios did not answer within {_LIST_TIMEOUT:.0f} seconds.")
    if listing.code != 0:
        raise RuntimeError(listing.problem)
    udids = _read_udids(listing.output)
    names = _collect([[program, "devicename", f"--udid={udid}"] for udid in udids], deadline, stop)
    return [_phone(udid, answer) for udid, answer in zip(udids, names, strict=True)]


def list_crash_reports(
    tool_dir: str, serial: str, stop: threading.Event | None = None
) -> list[str]:
    command = ["crash", "ls", _CRASH_PATTERN]
    output = _ask(tool_dir, serial, command, _CRASH_LIST_TIMEOUT, stop)
    try:
        names = json.loads(output)["files"] or []
    except ValueError, KeyError, TypeError:
        names = None
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        _log.error("go-ios crash ls gave an answer of an unknown shape")
        raise RuntimeError("zLog could not read the answer from go-ios.")
    return names


def copy_crash_reports(
    tool_dir: str, serial: str, folder: str, stop: threading.Event | None = None
) -> None:
    command = ["crash", "cp", _CRASH_PATTERN, folder]
    _ask(tool_dir, serial, command, _CRASH_COPY_TIMEOUT, stop)


def _ask(
    tool_dir: str,
    serial: str,
    arguments: list[str],
    seconds: float,
    stop: threading.Event | None,
) -> str:
    udid = serial.removeprefix(IOS_PREFIX)
    command = [os.path.join(tool_dir, IOS_PROGRAM), *arguments, f"--udid={udid}"]
    [answer] = _collect([command], time.monotonic() + seconds, stop or threading.Event())
    if answer is None:
        raise TimeoutError(f"go-ios did not answer within {seconds:.0f} seconds.")
    if answer.code != 0:
        problem = _without_udid(answer.problem, udid)
        raise UntrustedPhone(problem) if _is_untrusted(problem) else RuntimeError(problem)
    return answer.output


def _without_udid(problem: str, udid: str) -> str:
    written = re.escape(udid).replace(r"\-", "-?")
    return re.sub(written, "iPhone", problem, flags=re.IGNORECASE)


def _is_untrusted(problem: str) -> bool:
    return any(cause in problem for cause in _UNTRUSTED_CAUSES)


def _collect(
    commands: list[list[str]], deadline: float, stop: threading.Event
) -> list[_Answer | None]:
    processes: list[subprocess.Popen[str]] = []
    answers: list[_Answer | None] = [None] * len(commands)
    try:
        for command in commands:
            processes.append(start(command))
        waiting = dict(enumerate(processes))
        while waiting:
            expired = time.monotonic() >= deadline
            for index, process in list(waiting.items()):
                if stop.is_set():
                    raise InterruptedError("cancelled")
                try:
                    output, errors = process.communicate(timeout=_COLLECT_POLL)
                except subprocess.TimeoutExpired:
                    continue
                answers[index] = _Answer(process.returncode, output, errors)
                del waiting[index]
            if expired:
                break
    finally:
        for process in processes:
            _end(process)
    return answers


def _end(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.communicate(timeout=_KILL_TIMEOUT)


def _read_udids(output: str) -> list[str]:
    try:
        found = json.loads(output)["deviceList"] or []
    except ValueError, KeyError, TypeError:
        found = None
    if not isinstance(found, list):
        _log.error("go-ios list gave %r", output[:200])
        raise RuntimeError("zLog could not read the answer from go-ios.")
    valid = [udid for udid in found if isinstance(udid, str) and _UDID.fullmatch(udid)]
    return list(dict.fromkeys(valid))


def _phone(udid: str, answer: _Answer | None) -> Device:
    serial = IOS_PREFIX + udid
    if answer is None:
        _log.warning("An iPhone did not give its name in time")
        return Device(serial, "offline")
    if answer.code == 0:
        return Device(serial, "device", _read_name(answer.output))
    problem = answer.problem
    if _is_untrusted(problem):
        return Device(serial, "unauthorized")
    _log.warning("An iPhone did not give its name: %s", problem)
    return Device(serial, "offline")


def _read_name(output: str) -> str:
    try:
        name = json.loads(output)["devicename"]
    except ValueError, KeyError, TypeError:
        return ""
    return " ".join(name.split()) if isinstance(name, str) else ""


def _is_allowed(arguments: list[str]) -> bool:
    if arguments and _UDID_FLAG.fullmatch(arguments[-1]):
        arguments = arguments[:-1]
    match arguments:
        case ["list"] | ["devicename"] | ["list", "--details"]:
            return True
        case ["syslog", "--parse"] | ["ostrace"] | ["apps"]:
            return True
        case ["crash", "ls"]:
            return True
        case ["crash", "ls", pattern]:
            return not pattern.startswith("-")
        case ["crash", "cp", pattern, folder]:
            return not pattern.startswith("-") and not folder.startswith("-")
        case ["fsync", app, *rest] if app.startswith("--app="):
            return _is_file_read(rest)
        case ["fsync", *rest]:
            return _is_file_read(rest)
    return False


def _is_file_read(arguments: list[str]) -> bool:
    match arguments:
        case ["tree", path]:
            return path.startswith("--path=")
        case ["pull", source, target]:
            return source.startswith("--srcPath=") and target.startswith("--dstPath=")
    return False
