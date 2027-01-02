from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass

from zlog.core.devices import IOS_PREFIX
from zlog.core.iostool import IOS_PROGRAM

_UDID_FLAG = re.compile(r"--udid=[A-Za-z0-9-]+")
_DROP_MESSAGE = "failed reading os_trace entry"
_DROP_CAUSE = "failed to read"


@dataclass(frozen=True)
class Failure:
    message: str
    dropped: bool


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


def _is_allowed(arguments: list[str]) -> bool:
    if arguments and _UDID_FLAG.fullmatch(arguments[-1]):
        arguments = arguments[:-1]
    match arguments:
        case ["list", "--details"] | ["syslog", "--parse"] | ["ostrace"] | ["apps"]:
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
