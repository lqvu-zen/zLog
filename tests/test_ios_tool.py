from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

import pytest

from zlog.core.devices import Device
from zlog.ios import tool

PYTHON = getattr(sys, "_base_executable", None) or sys.executable
PHONES = """
import json, sys, time

def fail(msg, err=""):
    sys.stderr.write(json.dumps({"level": "WARN", "msg": "go-ios agent is not running."}) + "\\n")
    sys.stderr.write(json.dumps({"level": "ERROR", "msg": msg, "err": err}) + "\\n")
    sys.exit(1)

def phones(*udids):
    if sys.argv[1] == "list":
        print(json.dumps({"deviceList": list(udids)}))
        sys.exit(0)
    return sys.argv[2].removeprefix("--udid=")

def named(name):
    print(json.dumps({"devicename": name}))

NOT_PAIRED = "could not retrieve PairRecord with error: ReadPair failed, is the device paired?"

"""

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
        ["list", "--nojson"],
        ["devicename", "x"],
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
        ["list"],
        ["devicename"],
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


@pytest.fixture
def children(monkeypatch):
    started = []
    launch = subprocess.Popen

    def use(script):
        def fake(command, **options):
            child = launch([PYTHON, "-I", "-S", "-c", PHONES + script, *command[1:]], **options)
            started.append(child)
            return child

        monkeypatch.setattr(tool.subprocess, "Popen", fake)
        return started

    yield use
    for child in started:
        if child.poll() is None:
            child.kill()
            child.wait(20)


def test_an_untrusted_phone_does_not_hide_a_ready_one(children):
    children(
        "udid = phones('0000-00AA', '0000-00BB')\n"
        "if udid == '0000-00AA': fail('failed getting values', NOT_PAIRED)\n"
        "named('iPhone của Lan')\n"
    )
    assert tool.list_ios_devices("tools") == [
        Device("ios:0000-00AA", "unauthorized"),
        Device("ios:0000-00BB", "device", "iPhone của Lan"),
    ]


@pytest.mark.parametrize(
    ("err", "state"),
    [
        ("Lockdown: InvalidHostID", "unauthorized"),
        ("could not connect to usbmuxd", "offline"),
    ],
)
def test_a_phone_that_gives_no_name_is_untrusted_or_offline(children, err, state):
    children(f"phones('0000-00AA')\nfail('failed getting values', {err!r})\n")
    assert tool.list_ios_devices("tools") == [Device("ios:0000-00AA", state)]


def test_no_phone_is_an_empty_list_and_asks_no_names(children):
    started = children("phones()\n")
    assert tool.list_ios_devices("tools") == []
    assert len(started) == 1


def test_a_phone_listed_twice_is_listed_once_and_a_strange_udid_is_dropped(children):
    started = children("phones('0000-00AA', '0000-00AA', 'a b', '', 7)\nnamed(' My\\nphone ')\n")
    assert tool.list_ios_devices("tools") == [Device("ios:0000-00AA", "device", "My phone")]
    assert len(started) == 2


@pytest.mark.parametrize("answer", ["print('panic')", "print('[]')", "print('{}')", "pass"])
def test_a_list_that_cannot_be_read_says_so(children, answer):
    children(answer)
    with pytest.raises(RuntimeError, match="could not read the answer from go-ios"):
        tool.list_ios_devices("tools")


def test_a_failing_list_gives_its_cause(children):
    children("fail('failed getting device list', 'usbmuxd is not running')")
    with pytest.raises(RuntimeError, match="device list: usbmuxd is not running"):
        tool.list_ios_devices("tools")


def test_a_list_that_never_answers_is_given_up_and_ended(children, monkeypatch):
    monkeypatch.setattr(tool, "_LIST_TIMEOUT", 0.5)
    started = children("time.sleep(60)")
    with pytest.raises(TimeoutError, match="go-ios did not answer"):
        tool.list_ios_devices("tools")
    assert [child.poll() is None for child in started] == [False]


def test_a_phone_that_never_answers_does_not_hide_a_ready_one(children, monkeypatch):
    monkeypatch.setattr(tool, "_LIST_TIMEOUT", 3.0)
    started = children(
        "udid = phones('0000-00AA', '0000-00BB')\n"
        "if udid == '0000-00AA': time.sleep(60)\n"
        "named('Lan')\n"
    )
    assert tool.list_ios_devices("tools") == [
        Device("ios:0000-00AA", "offline"),
        Device("ios:0000-00BB", "device", "Lan"),
    ]
    assert [child.poll() is None for child in started] == [False, False, False]


def test_listing_phones_ends_early_when_told_to_stop(children):
    started = children("time.sleep(60)")
    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()
    begun = time.monotonic()
    with pytest.raises(InterruptedError):
        tool.list_ios_devices("tools", stop)
    assert time.monotonic() - begun < 4
    assert [child.poll() is None for child in started] == [False]
