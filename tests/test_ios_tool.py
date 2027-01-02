from __future__ import annotations

import os
import subprocess

import pytest

from zlog.ios import tool

PROGRAM = os.path.join("tools", "ios.exe")
WARNING = '{"level":"WARN","msg":"go-ios agent is not running."}'
TUNNEL_WARNING = '{"level":"WARN","msg":"failed to get tunnel info","udid":"0000-00"}'
UNPLUGGED = (
    '{"level":"ERROR","msg":"failed reading os_trace entry",'
    '"err":"ostrace: failed to read magic byte: EOF"}'
)


@pytest.fixture
def launches(monkeypatch):
    calls = []

    def launch(command, **options):
        calls.append((command, options))
        return "process"

    monkeypatch.setattr(tool.subprocess, "Popen", launch)
    return calls


def test_log_command_names_the_phone_without_the_prefix():
    assert tool.log_command("tools", "ios:00008120-0011AA") == [
        os.path.join("tools", "ios.exe"),
        "ostrace",
        "--udid=00008120-0011AA",
    ]


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--udid=abc"],
        ["ostrace", "--follow"],
        ["ostrace", "--follow", "--udid=abc"],
        ["ostrace", "--udid="],
        ["ostrace", "--udid=a b"],
        ["ostrace", "--udid=abc", "--udid=abc"],
        ["ostrace", "--udid=abc", "--verbose"],
        ["syslog"],
        ["syslog", "--parse", "--follow"],
        ["list"],
        ["apps", "--filesharing"],
        ["crash", "rm", "*", "x"],
        ["crash", "ls", "--remove"],
        ["crash", "ls", "a", "b"],
        ["crash", "cp", "*"],
        ["crash", "cp", "-x", "folder"],
        ["crash", "cp", "*", "-x"],
        ["fsync", "rm", "--path=a"],
        ["fsync", "--app=x", "rm", "--path=a"],
        ["fsync", "push", "--srcPath=a", "--dstPath=b"],
        ["fsync", "mkdir", "--path=a"],
        ["fsync", "tree"],
        ["fsync", "tree", "--follow"],
        ["fsync", "pull", "--srcPath=a", "--remove"],
        ["fsync", "pull", "--force", "--dstPath=b"],
        ["fsync", "--verbose", "tree", "--path=a"],
        ["file", "push", "--local=a", "--remote=b"],
        ["install", "--path=a"],
        ["reboot"],
    ],
)
def test_any_other_command_is_refused_before_it_starts(launches, arguments):
    with pytest.raises(ValueError, match="does not run"):
        tool.start([PROGRAM, *arguments])
    assert launches == []


def test_go_ios_is_never_looked_up_without_a_folder(launches):
    with pytest.raises(FileNotFoundError):
        tool.start(tool.log_command("", "ios:00008120-0011AA"))
    assert launches == []


@pytest.mark.parametrize("phone", [[], ["--udid=00008120-0011AA"]])
@pytest.mark.parametrize(
    "arguments",
    [
        ["list", "--details"],
        ["syslog", "--parse"],
        ["ostrace"],
        ["crash", "ls"],
        ["crash", "ls", "*.ips"],
        ["crash", "cp", "a.ips", "folder"],
        ["apps"],
        ["fsync", "tree", "--path=."],
        ["fsync", "--app=com.example", "tree", "--path=Documents"],
        ["fsync", "pull", "--srcPath=a", "--dstPath=b"],
        ["fsync", "--app=com.example", "pull", "--srcPath=a", "--dstPath=b"],
    ],
)
def test_the_read_only_commands_start(launches, arguments, phone):
    command = [PROGRAM, *arguments, *phone]
    assert tool.start(command) == "process"
    assert [call[0] for call in launches] == [command]


def test_go_ios_starts_with_no_console_and_its_errors_apart(launches, monkeypatch):
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    tool.start([PROGRAM, "ostrace"])
    assert launches[0][1] == {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "encoding": "utf-8",
        "errors": "replace",
        "creationflags": 0x08000000,
    }


def test_go_ios_starts_where_there_is_no_console_flag(launches, monkeypatch):
    monkeypatch.delattr(subprocess, "CREATE_NO_WINDOW", raising=False)
    tool.start([PROGRAM, "ostrace"])
    assert launches[0][1]["creationflags"] == 0


def test_an_unplugged_phone_is_a_drop():
    assert tool.read_failure([WARNING, TUNNEL_WARNING, UNPLUGGED]) == tool.Failure(
        "failed reading os_trace entry: ostrace: failed to read magic byte: EOF", True
    )


@pytest.mark.parametrize(
    ("msg", "err"),
    [
        ("failed reading os_trace entry", "ostrace: unexpected magic byte 0x7"),
        ("failed reading os_trace entry", "ostrace: entry too short"),
        ("failed to connect", "failed to read"),
    ],
)
def test_any_other_error_is_not_a_drop(msg, err):
    line = f'{{"level":"ERROR","msg":"{msg}","err":"{err}"}}'
    assert tool.read_failure([line]) == tool.Failure(f"{msg}: {err}", False)


def test_the_last_error_counts_and_may_have_no_cause():
    last = '{"level":"ERROR","msg":"device not found"}'
    assert tool.read_failure([UNPLUGGED, last, WARNING]) == tool.Failure("device not found", False)


def test_warnings_and_plain_text_are_not_failures():
    assert tool.read_failure([WARNING, TUNNEL_WARNING, "panic: ERROR", "[]", ""]) is None
