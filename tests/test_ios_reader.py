from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

import pytest
from PySide6.QtCore import Qt

from zlog.ios import reader as reader_module
from zlog.ios import tool
from zlog.ios.reader import IosLogReader

PYTHON = getattr(sys, "_base_executable", None) or sys.executable
TIMEOUT = 20

PRELUDE = """
import json, os, subprocess, sys, time

def row(message, pid=73, name="backboardd"):
    return json.dumps({
        "pid": pid, "timestamp": "2026-12-26T21:32:46.314521+07:00", "levelName": "Error",
        "threadId": 5, "filename": "/usr/libexec/" + name, "message": message,
    }) + "\\n"

def out(*rows):
    sys.stdout.write("".join(rows))
    sys.stdout.flush()

def err(level, msg, err=""):
    sys.stderr.write(json.dumps({"level": level, "msg": msg, "err": err}) + "\\n")
    sys.stderr.flush()

"""


class Capture:
    def __init__(self, serial: str, tool_dir: str):
        self.events: list[tuple] = []
        self.reader = IosLogReader(serial, tool_dir)
        direct = Qt.ConnectionType.DirectConnection
        self.reader.process_names.connect(lambda n: self.events.append(("names", n)), direct)
        self.reader.batch_ready.connect(lambda b: self.events.append(("rows", b)), direct)
        self.reader.error.connect(lambda e: self.events.append(("error", e)), direct)
        self.reader.stream_ended.connect(lambda: self.events.append(("ended", None)), direct)

    def of(self, kind: str) -> list:
        return [value for name, value in list(self.events) if name == kind]

    @property
    def messages(self) -> list[str]:
        return [row.message for batch in self.of("rows") for row in batch]

    def run_to_end(self) -> None:
        self.reader.start()
        wait_until(self.reader.isFinished)


def wait_until(condition) -> None:
    deadline = time.monotonic() + TIMEOUT
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


@pytest.fixture
def children():
    return []


@pytest.fixture
def capture(qapp, monkeypatch, tmp_path, children):
    captures = []
    launch = subprocess.Popen

    def build(script: str | None = None, serial: str = "ios:0000-00AA", folder=tmp_path) -> Capture:
        if script is not None:

            def fake(command, **options):
                child = launch([PYTHON, "-I", "-S", "-c", PRELUDE + script], **options)
                children.append(child)
                return child

            monkeypatch.setattr(tool.subprocess, "Popen", fake)
        captures.append(Capture(serial, str(folder)))
        return captures[-1]

    yield build
    for child in children:
        if child.poll() is None:
            child.kill()
            child.wait(TIMEOUT)
    for made in captures:
        made.reader.stop()


def test_rows_arrive_with_each_process_name_before_its_batch(capture):
    made = capture(
        "out(row('one'), row('two\\nthree', 0, 'kernel'), 'not json\\n')\n"
        "time.sleep(1)\n"
        "out(row('four'), row('five', 0, 'launchd'))\n"
    )
    made.run_to_end()
    assert made.reader.serial == "ios:0000-00AA"
    assert made.messages == ["one", "two", "three", "not json", "four", "five"]
    first = made.of("rows")[0][0]
    assert (first.time, first.pid, first.tid, first.level, first.tag) == (
        "12-26 21:32:46.314",
        "73",
        "5",
        "E",
        "backboardd",
    )
    sent = [pair for names in made.of("names") for pair in names.items()]
    assert sorted(sent) == [("0", "kernel"), ("0", "launchd"), ("73", "backboardd")]
    known = set()
    for kind, value in made.events:
        if kind == "names":
            known |= set(value)
        elif kind == "rows":
            assert {row.pid for row in value if row.pid} <= known
    assert made.events[-1] == ("ended", None)
    assert made.of("error") == []


def test_rows_before_a_silence_arrive_without_a_stop_and_stop_ends_the_child(capture, children):
    made = capture("out(row('a'), row('b'), row('c'))\ntime.sleep(60)\n")
    made.reader.start()
    wait_until(lambda: made.messages == ["a", "b", "c"])
    made.reader.stop()
    assert made.reader.isFinished()
    assert children[0].poll() is not None
    assert made.of("ended") == made.of("error") == []


def test_a_stop_before_the_start_launches_nothing(capture, children):
    made = capture("out(row('a'))")
    made.reader.stop()
    made.run_to_end()
    assert children == []
    assert made.events == []


def test_a_stop_while_rows_stream_ends_the_child(capture, children):
    made = capture("while True:\n    out(row('busy'))\n")
    made.reader.start()
    wait_until(lambda: made.messages)
    made.reader.stop()
    assert made.reader.isFinished()
    assert children[0].poll() is not None
    assert made.of("ended") == made.of("error") == []


def test_a_stop_sends_the_collected_rows_at_once(capture, monkeypatch):
    monkeypatch.setattr(reader_module, "_FLUSH_INTERVAL", 30)
    parsed = []
    parse = reader_module.parse_ios_line

    def counted(line):
        parsed.append(line)
        return parse(line)

    monkeypatch.setattr(reader_module, "parse_ios_line", counted)
    made = capture("out(row('a'), row('b'))\ntime.sleep(60)\n")
    made.reader.start()
    wait_until(lambda: len(parsed) == 2)
    assert made.messages == []
    started = time.monotonic()
    made.reader.stop()
    assert time.monotonic() - started < 10
    assert made.messages == ["a", "b"]


def test_a_stop_does_not_wait_for_a_grandchild_that_holds_the_output(capture, children):
    made = capture(
        "held = subprocess.Popen([sys.executable, '-I', '-S', '-c',"
        " 'import time; time.sleep(40)'], stdout=sys.stdout)\n"
        "out(row('held', held.pid))\n"
        "time.sleep(60)\n"
    )
    made.reader.start()
    wait_until(lambda: made.messages == ["held"])
    grandchild = int(made.of("rows")[0][0].pid)
    started = time.monotonic()
    try:
        made.reader.stop()
        elapsed = time.monotonic() - started
    finally:
        os.kill(grandchild, signal.SIGTERM)
    assert elapsed < 15
    assert children[0].poll() is not None
    assert made.of("ended") == made.of("error") == []


def test_a_stop_is_quick_when_the_output_closed_but_go_ios_runs_on(capture, children, monkeypatch):
    monkeypatch.setattr(reader_module, "_END_TIMEOUT", 30)
    made = capture("out(row('last'))\nos.close(1)\ntime.sleep(60)\n")
    made.reader.start()
    wait_until(lambda: made.messages == ["last"] and children[0].stdout.closed)
    time.sleep(0.5)
    assert made.reader.isRunning()
    started = time.monotonic()
    made.reader.stop()
    assert time.monotonic() - started < 10
    assert children[0].poll() is not None
    assert made.of("ended") == made.of("error") == []


def test_output_that_closes_while_go_ios_runs_on_is_an_error(capture, children, monkeypatch):
    monkeypatch.setattr(reader_module, "_END_TIMEOUT", 0.5)
    made = capture("os.close(1)\ntime.sleep(60)\n")
    made.run_to_end()
    assert made.events == [("error", "go-ios closed its log but did not exit.")]
    assert children[0].poll() is not None


def test_an_unplugged_phone_ends_the_stream_without_an_error(capture):
    made = capture(
        "err('WARN', 'failed to get tunnel info')\n"
        "out(row('last'))\n"
        "err('ERROR', 'failed reading os_trace entry',"
        " 'ostrace: failed to read magic byte: EOF')\n"
        "sys.exit(1)\n"
    )
    made.run_to_end()
    assert made.messages == ["last"]
    assert made.of("ended") == [None]
    assert made.of("error") == []


def test_another_failure_is_an_error_and_no_row(capture):
    made = capture(
        "err('WARN', 'go-ios agent is not running')\n"
        "err('ERROR', 'device not found', 'no such udid')\n"
        "sys.exit(1)\n"
    )
    made.run_to_end()
    assert made.events == [("error", "device not found: no such udid")]


def test_an_exit_code_with_no_reason_is_an_error(capture):
    made = capture("err('WARN', 'go-ios agent is not running')\nsys.exit(3)\n")
    made.run_to_end()
    assert made.events == [("error", "go-ios stopped with exit code 3.")]


def test_a_missing_program_names_the_folder_and_the_menu(capture, tmp_path):
    made = capture()
    made.run_to_end()
    assert made.events == [
        (
            "error",
            f"Could not find go-ios in '{tmp_path}'. Use File → Set up iPhone… to get it.",
        )
    ]


def test_no_folder_launches_nothing_and_names_the_menu(capture, children):
    made = capture("out(row('a'))", folder="")
    made.run_to_end()
    assert children == []
    assert made.events == [("error", "Could not find go-ios. Use File → Set up iPhone… to get it.")]


def test_a_program_windows_will_not_start_is_an_error(capture, monkeypatch):
    def refuse(command, **options):
        raise PermissionError("access denied")

    made = capture()
    monkeypatch.setattr(tool.subprocess, "Popen", refuse)
    made.run_to_end()
    assert made.events == [("error", "Could not start go-ios: access denied")]


def test_a_phone_with_no_id_is_refused(capture, children):
    made = capture("out(row('a'))", serial="ios:")
    made.run_to_end()
    assert children == []
    assert [kind for kind, _ in made.events] == ["error"]


def test_a_flood_of_errors_does_not_stall_the_log(capture):
    made = capture("sys.stderr.write(('x' * 99 + '\\n') * 3000)\nout(row('after'))\n")
    made.run_to_end()
    assert made.messages == ["after"]
    assert made.of("ended") == [None]


def test_a_fault_while_reading_keeps_the_rows_and_says_why(capture, children, monkeypatch):
    parse = reader_module.parse_ios_line

    def faulty(line):
        if "bad" in line:
            raise RuntimeError("broken")
        return parse(line)

    monkeypatch.setattr(reader_module, "parse_ios_line", faulty)
    made = capture("out(row('good'), row('fine'), row('bad'))\ntime.sleep(60)\n")
    made.run_to_end()
    assert made.messages == ["good", "fine"]
    assert made.events[-1] == ("error", "iPhone log reading stopped: broken")
    assert made.of("ended") == []
    assert children[0].poll() is not None
