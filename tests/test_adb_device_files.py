from __future__ import annotations

import io
import logging
import os
import re
import shlex
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from zlog.adb import device_files as df
from zlog.core.device_files import (
    CancelToken,
    CopyCancelled,
    DeviceFile,
    DeviceFileError,
    DeviceLocation,
    DeviceToolMissing,
    ItemRefused,
    copy_to_pc,
)

APP = "com.example.shop"
PRIVATE, SHARED, STORAGE = df.AdbDeviceFileSource.places
FOLDER, FILE, LINK, SOCKET = "41f8", "81a4", "a1ff", "c1ff"
RAW_BYTES = b"one\r\ntwo\n\x00\xff\xfe\x1b[0m\r\n"
ODD_PATH = "/sdcard/it's $HOME a\nb"
SH = shutil.which("sh")
needs_sh = pytest.mark.skipif(SH is None, reason="needs a POSIX shell")
posix_only = pytest.mark.skipif(os.name == "nt", reason="Windows can't hold these names or modes")


def record(mode: str, size: int, modified: int, name: str) -> bytes:
    return f"{mode} {size} {modified} ./{name}\n".encode()


class FakeAdb:
    def __init__(self):
        self.replies: dict[tuple[str, str], tuple[bytes, int]] = {}
        self.stderr = b""
        self.commands: list[list[str]] = []
        self.kwargs: list[dict] = []
        self.missing = False
        self.hangs = False
        self.cuts_trailer = False
        self.chunk = 1 << 20
        self.started = threading.Event()
        self.processes: list[FakeProcess] = []

    def folder(self, path: str, output: bytes = b"", code: int = 0) -> None:
        self.replies["list", path] = (output, code)

    def file(self, path: str, output: bytes = b"", code: int = 0) -> None:
        self.replies["copy", path] = (output, code)

    def __call__(self, command, **kwargs):
        if self.missing:
            raise FileNotFoundError(command[0])
        self.commands.append(command)
        self.kwargs.append(kwargs)
        script = command[-1]
        marker = re.search(r"; s=\$\?; echo; echo ([0-9a-f]{32}) \$s\Z", script).group(1)
        output, code = self.replies[asked(script)]
        if not self.cuts_trailer:
            output += f"\n{marker} {code}\n".encode()
        process = FakeProcess(self, output)
        self.processes.append(process)
        return process


def asked(script: str) -> tuple[str, str]:
    if "pm list packages" in script:
        return "apps", ""
    words = shlex.split(script)
    inner = shlex.split(words[4]) if words[0] == "run-as" else words[1:]
    path = inner[0].removeprefix("p=").removesuffix(";")
    return ("copy" if "cat" in inner else "list"), path


class FakePipe:
    def __init__(self, process: FakeProcess, output: bytes):
        self._process = process
        self._data = io.BytesIO(output)

    def read1(self, size: int) -> bytes:
        chunk = self._data.read(min(size, self._process.adb.chunk))
        if not chunk or not self._process.adb.hangs:
            return chunk
        self._process.adb.started.set()
        self._process.killed.wait(10)
        return b""


class FakeProcess:
    def __init__(self, adb: FakeAdb, output: bytes):
        self.adb = adb
        self.killed = threading.Event()
        self.stdout = FakePipe(self, output)
        self._output = output

    def communicate(self, timeout=None):
        if self.adb.hangs and not self.killed.is_set():
            self.adb.started.set()
            if not self.killed.wait(timeout):
                raise subprocess.TimeoutExpired("adb", timeout)
        return (b"" if self.adb.hangs else self._output), self.adb.stderr

    def kill(self):
        self.killed.set()


@pytest.fixture
def adb(monkeypatch):
    fake = FakeAdb()
    monkeypatch.setattr(df.subprocess, "Popen", fake)
    return fake


@pytest.fixture
def source(adb):
    return df.AdbDeviceFileSource("SERIAL1", "/opt/adb")


def names(listing) -> list[tuple[str, str]]:
    return [(entry.name, entry.kind) for entry in listing.entries]


def copy(source, location: DeviceLocation, target: Path) -> list[int]:
    counts: list[int] = []
    source.copy_file(location, target, counts.append, CancelToken())
    return counts


def test_installed_apps_are_listed(adb, source):
    adb.replies["apps", ""] = (b"package:org.b\r\npackage:com.a\nnoise\npackage:bad;name\n", 0)

    apps = source.list_apps(CancelToken())

    assert apps.names == ("com.a", "org.b")
    assert apps.notice == ""


def test_an_unreadable_app_list_says_to_type_the_name(adb, source):
    adb.replies["apps", ""] = (b"", 1)

    apps = source.list_apps(CancelToken())

    assert apps.names == ()
    assert "Type the app's package name" in apps.notice


def test_storage_lists_and_opens_folders_like_a_real_phone(adb, source):
    adb.folder(
        "/sdcard",
        record("45f8", 3452, 1791296873, ".$Trash$")
        + record("81b0", 12, 1791296900, "zlog.txt")
        + record("45f9", 3452, 1787219524, "Android")
        + record("45f8", 3452, 1791296220, "MIUI"),
    )
    adb.folder("/sdcard/Android", record(FOLDER, 3452, 5, "data"))

    root = source.open_place(STORAGE, "")
    listing = source.list_folder(root, CancelToken())
    inner = source.list_folder(root.child("Android"), CancelToken())

    assert listing.entries == (
        DeviceFile(".$Trash$", "folder", 3452, 1791296873),
        DeviceFile("Android", "folder", 3452, 1787219524),
        DeviceFile("MIUI", "folder", 3452, 1791296220),
        DeviceFile("zlog.txt", "file", 12, 1791296900),
    )
    assert listing.notice == ""
    assert names(inner) == [("data", "folder")]


def test_an_apps_private_and_shared_folders_open(adb, source):
    adb.folder(f"/data/data/{APP}", record(FOLDER, 1, 1, "files"))
    adb.folder(f"/data/data/{APP}/files", record(FILE, 9, 1, "app.db"))
    adb.folder(f"/sdcard/Android/data/{APP}", record("45f8", 3452, 1, "cache"))

    private = source.open_place(PRIVATE, APP)
    shared = source.open_place(SHARED, APP)

    assert names(source.list_folder(private, CancelToken())) == [("files", "folder")]
    assert names(source.list_folder(private.child("files"), CancelToken())) == [("app.db", "file")]
    assert names(source.list_folder(shared, CancelToken())) == [("cache", "folder")]
    assert [command[-1].startswith(f"run-as {APP} sh -c ") for command in adb.commands] == [
        True,
        True,
        False,
    ]


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("/sdcard/Download/", DeviceLocation("/sdcard/Download")),
        ("  //sdcard/a/../b", DeviceLocation("/sdcard/b")),
        ("/../..", DeviceLocation("/")),
        (f"/data/data/{APP}", DeviceLocation("", APP)),
        (f"/data/data/{APP}/files/logs", DeviceLocation("files/logs", APP)),
        (f"/data/user/0/{APP}/files", DeviceLocation("files", APP)),
        (f"/data/data/{APP}/../../local", DeviceLocation("/data/local")),
        ("/data/data/bad;name/files", DeviceLocation("/data/data/bad;name/files")),
        ("/data/data", DeviceLocation("/data/data")),
    ],
)
def test_a_typed_path_is_resolved(source, typed, expected):
    location = source.locate(typed)

    assert location == expected
    assert source.locate(source.display_path(location)) == expected


@pytest.mark.parametrize("typed", ["", "sdcard", "../x", "/sd\0card"])
def test_a_typed_path_must_be_absolute(source, typed):
    with pytest.raises(ItemRefused, match="full path"):
        source.locate(typed)


def test_going_up_stops_at_the_root():
    assert DeviceLocation("files/logs", APP).parent == DeviceLocation("files", APP)
    assert DeviceLocation("files", APP).parent == DeviceLocation("", APP)
    assert DeviceLocation("", APP).parent is None
    assert DeviceLocation("/sdcard").parent == DeviceLocation("/")
    assert DeviceLocation("/").parent is None
    assert DeviceLocation("/").child("sdcard") == DeviceLocation("/sdcard")


def test_links_special_files_and_unreadable_names_are_told_apart():
    entries = df.parse_listing(
        record(LINK, 4, 1, "link")
        + record(SOCKET, 0, 1, "socket")
        + b"81a4 3 1 ./bad\xff\n"
        + record(FILE, 7, -5, "old")
    )

    assert entries == (
        DeviceFile("bad\ufffd", "unreadable", 3, 1),
        DeviceFile("link", "link", 4, 1),
        DeviceFile("old", "file", 7, -5),
        DeviceFile("socket", "special", 0, 1),
    )


def test_a_newline_in_a_name_can_not_forge_an_entry():
    forged = "a\n81a4 5 0 .\n"
    entries = df.parse_listing(record(FILE, 1, 1, forged) + record(FILE, 2, 2, "b\n"))

    assert [(entry.name, entry.size) for entry in entries] == [(forged, 1), ("b\n", 2)]


@pytest.mark.parametrize(
    ("output", "code", "message"),
    [
        (b"", 41, "no such folder"),
        (b"", 42, "not a folder"),
        (b"", 43, "refused to open this folder"),
        (b"", 44, "could not read this folder"),
        (b"stat: Unknown option c\n", 0, "could not read this folder"),
        (b"", 127, "could not read this folder"),
    ],
)
def test_each_folder_failure_says_what_happened(adb, source, output, code, message):
    adb.folder("/sdcard/x", output, code)

    with pytest.raises(ItemRefused, match=message):
        source.list_folder(DeviceLocation("/sdcard/x"), CancelToken())


def test_an_empty_folder_and_a_partly_read_one_are_not_failures(adb, source):
    adb.folder("/sdcard/empty")
    adb.folder("/sdcard/part", record(FILE, 1, 1, "seen"), 44)

    empty = source.list_folder(DeviceLocation("/sdcard/empty"), CancelToken())
    part = source.list_folder(DeviceLocation("/sdcard/part"), CancelToken())

    assert (empty.entries, empty.notice) == ((), "")
    assert names(part) == [("seen", "file")]
    assert "incomplete" in part.notice


@pytest.mark.parametrize(
    ("said", "message"),
    [
        (f"run-as: package not debuggable: {APP}\n", "only for debuggable builds"),
        (f"run-as: Package '{APP}' is not debuggable\n", "only for debuggable builds"),
        (f"run-as: unknown package: {APP}\n", f"no app called {APP}"),
        (f"run-as: Package '{APP}' is unknown\n", f"no app called {APP}"),
        ("run-as: couldn't stat /data/user/0/com.unknown.x\n", "refused to open this"),
    ],
)
def test_run_as_failures_explain_themselves_and_leave_no_file(adb, source, tmp_path, said, message):
    adb.folder(f"/data/data/{APP}", said.encode(), 1)
    adb.file(f"/data/data/{APP}/app.db", said.encode(), 1)

    with pytest.raises(ItemRefused, match=message):
        source.list_folder(DeviceLocation("", APP), CancelToken())
    with pytest.raises(ItemRefused, match=message):
        copy(source, DeviceLocation("app.db", APP), tmp_path / "app.db")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("app", ["", APP])
@pytest.mark.parametrize("contents", [b"password=hunter2", b"run-as: hunter2"])
def test_a_failed_copy_never_logs_the_files_contents(adb, source, tmp_path, caplog, app, contents):
    location = DeviceLocation("secret.txt" if app else "/sdcard/secret.txt", app)
    adb.file(source.display_path(location), contents, 137)
    monitored = logging.getLogger("zlog")
    monitored.addHandler(caplog.handler)
    try:
        with pytest.raises(ItemRefused):
            source.copy_file(location, tmp_path / "f", lambda _n: None, CancelToken())
    finally:
        monitored.removeHandler(caplog.handler)

    assert "137" in caplog.text
    assert "hunter2" not in caplog.text


def test_a_failed_listing_logs_what_the_phone_said(adb, source, caplog):
    adb.folder("/sdcard", b"sh: find: not found", 127)
    monitored = logging.getLogger("zlog")
    monitored.addHandler(caplog.handler)
    try:
        with pytest.raises(ItemRefused):
            source.list_folder(DeviceLocation("/sdcard"), CancelToken())
    finally:
        monitored.removeHandler(caplog.handler)

    assert "sh: find: not found" in caplog.text


@pytest.mark.parametrize("chunk", [1, 7, 40, 1 << 20])
@pytest.mark.parametrize(
    "contents",
    [
        b"",
        RAW_BYTES,
        b"x" * 100 + b"\n",
        b"\n" + b"0" * 32 + b" 0\n",
        RAW_BYTES * 20 + b"\n" + b"f" * 32 + b" 43\n",
    ],
)
def test_a_file_is_copied_byte_for_byte(adb, source, tmp_path, contents, chunk):
    adb.chunk = chunk
    adb.file("/sdcard/log.txt", contents)

    counts = copy(source, DeviceLocation("/sdcard/log.txt"), tmp_path / "log.txt")

    assert (tmp_path / "log.txt").read_bytes() == contents
    assert sum(counts) == len(contents)


def test_a_missing_trailer_removes_the_file_and_reports_a_lost_phone(adb, source, tmp_path):
    adb.cuts_trailer = True
    adb.file("/sdcard/log.txt", RAW_BYTES * 100)

    with pytest.raises(DeviceFileError, match="no longer connected") as caught:
        copy(source, DeviceLocation("/sdcard/log.txt"), tmp_path / "log.txt")

    assert not isinstance(caught.value, ItemRefused)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("code", "message"),
    [
        (41, "no such file"),
        (42, "not an ordinary file"),
        (43, "refused to open this file"),
        (44, "to the end"),
    ],
)
def test_a_refused_file_leaves_nothing_behind(adb, source, tmp_path, code, message):
    adb.file("/sdcard/log.txt", b"half", code)

    with pytest.raises(ItemRefused, match=message):
        copy(source, DeviceLocation("/sdcard/log.txt"), tmp_path / "log.txt")

    assert list(tmp_path.iterdir()) == []


def test_copying_never_touches_a_file_already_on_the_pc(adb, source, tmp_path):
    (tmp_path / "log.txt").write_bytes(b"mine")

    with pytest.raises(FileExistsError):
        copy(source, DeviceLocation("/sdcard/log.txt"), tmp_path / "log.txt")

    assert (tmp_path / "log.txt").read_bytes() == b"mine"
    assert adb.commands == []


def test_a_failed_write_stops_adb_and_removes_the_file(adb, source, tmp_path):
    adb.file("/sdcard/log.txt", RAW_BYTES * 100)

    def fail(_count):
        raise OSError(28, "No space left on device")

    with pytest.raises(OSError, match="No space"):
        source.copy_file(DeviceLocation("/sdcard/log.txt"), tmp_path / "x", fail, CancelToken())

    assert adb.processes[0].killed.is_set()
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def fixed_marker(monkeypatch):
    monkeypatch.setattr(df.secrets, "token_hex", lambda _count: "ab" * 16)


def test_listing_a_hostile_path_sends_exactly_this(adb, source, fixed_marker):
    adb.folder(ODD_PATH)

    source.list_folder(DeviceLocation(ODD_PATH), CancelToken())

    assert adb.commands == [
        [
            "/opt/adb",
            "-s",
            "SERIAL1",
            "exec-out",
            "( p='/sdcard/it'\"'\"'s $HOME a\nb'; "
            '[ -e "$p" ] || exit 41; [ -d "$p" ] || exit 42; '
            'cd -- "$p" 2>/dev/null || exit 43; [ -r . ] || exit 43; '
            "find . -mindepth 1 -maxdepth 1 -exec stat -c '%f %s %Y %n' {} + 2>/dev/null"
            " || exit 44 ); s=$?; echo; echo abababababababababababababababab $s",
        ]
    ]
    assert not any(kwargs.get("shell") for kwargs in adb.kwargs)


def test_copying_a_hostile_private_path_sends_exactly_this(adb, source, fixed_marker, tmp_path):
    adb.file(f"/data/data/{APP}/it's $x a\nb", b"")

    copy(source, DeviceLocation("it's $x a\nb", APP), tmp_path / "x")

    quote = "'\"'\"'"
    inner_quote = f'{quote}"{quote}"{quote}'
    assert adb.commands[0][-1] == (
        f"run-as {APP} sh -c 'p={quote}/data/data/{APP}/it{inner_quote}s $x a\nb{quote}; "
        '[ -L "$p" ] && exit 42; [ -e "$p" ] || exit 41; [ -f "$p" ] || exit 42; '
        '[ -r "$p" ] || exit 43; cat -- "$p" 2>/dev/null || exit 44\' 2>&1; '
        "s=$?; echo; echo abababababababababababababababab $s"
    )


@pytest.mark.parametrize(
    "package", ["", "a b", "a;reboot", "$(id)", "-x", "1a", "a..b", "a.", "a/../b", "a\n", "é"]
)
def test_a_bad_package_name_never_reaches_adb(adb, source, tmp_path, package):
    for place in (PRIVATE, SHARED):
        with pytest.raises(ItemRefused, match="package name"):
            source.open_place(place, package)
    if package:
        with pytest.raises(ItemRefused, match="package name"):
            source.list_folder(DeviceLocation("files", package), CancelToken())
        with pytest.raises(ItemRefused, match="package name"):
            copy(source, DeviceLocation("files", package), tmp_path / "x")
    assert adb.commands == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("action", ["list", "copy"])
def test_cancelling_while_adb_hangs_kills_it(adb, source, tmp_path, action):
    adb.hangs = True
    location = DeviceLocation("/sdcard/x")
    adb.folder("/sdcard/x")
    adb.file("/sdcard/x", b"half of a file")
    token = CancelToken()
    raised: list[Exception] = []

    def work():
        try:
            if action == "list":
                source.list_folder(location, token)
            else:
                source.copy_file(location, tmp_path / "x", lambda _count: None, token)
        except DeviceFileError as exc:
            raised.append(exc)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    assert adb.started.wait(5)
    token.cancel()
    thread.join(5)

    assert not thread.is_alive()
    assert [type(exc) for exc in raised] == [CopyCancelled]
    assert adb.processes[0].killed.is_set()
    assert list(tmp_path.iterdir()) == []


def test_a_cancelled_token_starts_nothing_and_a_new_one_works(adb, source):
    adb.folder("/sdcard")
    token = CancelToken()
    token.cancel()

    with pytest.raises(CopyCancelled):
        source.list_folder(DeviceLocation("/sdcard"), token)
    assert adb.commands == []

    assert source.list_folder(DeviceLocation("/sdcard"), CancelToken()).entries == ()


def test_a_process_attached_after_the_cancel_is_killed():
    token = CancelToken()
    killed = threading.Event()
    token.cancel()

    with pytest.raises(CopyCancelled), token.attached(killed.set):
        pytest.fail("a cancelled token must not run anything")

    assert killed.is_set()


def test_the_adb_path_can_be_looked_up_for_each_command(adb):
    paths = iter(["old-adb", "new-adb"])
    source = df.AdbDeviceFileSource("SERIAL", lambda: next(paths))
    adb.folder("/sdcard")

    source.list_folder(DeviceLocation("/sdcard"), CancelToken())
    source.list_folder(DeviceLocation("/sdcard"), CancelToken())

    assert [command[0] for command in adb.commands] == ["old-adb", "new-adb"]


def test_a_missing_adb_is_its_own_error(adb, source, tmp_path):
    adb.missing = True

    with pytest.raises(DeviceToolMissing, match="adb was not found"):
        source.list_apps(CancelToken())
    with pytest.raises(DeviceToolMissing):
        copy_to_pc(
            source,
            DeviceLocation("/sdcard"),
            [DeviceFile("log.txt", "file", 1)],
            tmp_path,
            lambda _progress: None,
            CancelToken(),
        )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("said", "message"),
    [
        (b"error: device unauthorized.\n", "hasn't allowed this PC"),
        (b"error: device 'SERIAL1' not found\n", "no longer connected"),
    ],
)
def test_adb_errors_about_the_phone_stop_everything(adb, source, said, message):
    adb.cuts_trailer = True
    adb.stderr = said
    adb.folder("/sdcard")

    with pytest.raises(DeviceFileError, match=message) as caught:
        source.list_folder(DeviceLocation("/sdcard"), CancelToken())

    assert not isinstance(caught.value, ItemRefused)


def test_a_folder_that_takes_too_long_says_so(adb, source, monkeypatch):
    monkeypatch.setattr(df, "_LIST_SECONDS", 0.01)
    adb.hangs = True
    adb.folder("/sdcard")

    with pytest.raises(ItemRefused, match="took too long"):
        source.list_folder(DeviceLocation("/sdcard"), CancelToken())

    assert adb.processes[0].killed.is_set()


def test_a_whole_private_folder_is_copied_byte_for_byte(adb, source, tmp_path):
    root = f"/data/data/{APP}"
    adb.folder(f"{root}/files", record(FILE, 5, 1, "a.bin") + record(FOLDER, 1, 1, "logs"))
    adb.folder(f"{root}/files/logs", record(FILE, 5, 1, "b.txt") + record(FOLDER, 1, 1, "none"))
    adb.folder(f"{root}/files/logs/none")
    adb.file(f"{root}/files/a.bin", RAW_BYTES)
    adb.file(f"{root}/files/logs/b.txt", RAW_BYTES * 3)

    result = copy_to_pc(
        source,
        DeviceLocation("", APP),
        [DeviceFile("files", "folder")],
        tmp_path,
        lambda _progress: None,
        CancelToken(),
    )

    assert (tmp_path / "files" / "a.bin").read_bytes() == RAW_BYTES
    assert (tmp_path / "files" / "logs" / "b.txt").read_bytes() == RAW_BYTES * 3
    assert list((tmp_path / "files" / "logs" / "none").iterdir()) == []
    assert (len(result.saved), result.files, result.problems, result.stopped) == (2, 2, (), "")


@pytest.fixture
def phone(monkeypatch, tmp_path):
    root = tmp_path / "phone"
    tools = tmp_path / "bin"
    root.mkdir()
    tools.mkdir()
    run_as = tools / "run-as"
    run_as.write_text('#!/bin/sh\nshift\nexec "$@"\n', newline="\n")
    run_as.chmod(0o755)
    real_popen = subprocess.Popen
    path = os.pathsep.join([str(tools), str(Path(SH).parent), os.environ["PATH"]])

    def run_in_sh(command, **kwargs):
        return real_popen([SH, "-c", command[-1]], env={**os.environ, "PATH": path}, **kwargs)

    monkeypatch.setattr(df.subprocess, "Popen", run_in_sh)
    monkeypatch.setattr(df, "_PRIVATE_ROOT", root.as_posix())
    return root


@pytest.fixture
def shell_source(phone):
    return df.AdbDeviceFileSource("SERIAL1", "/opt/adb")


@needs_sh
@pytest.mark.parametrize("private", [False, True])
def test_a_real_shell_lists_and_copies_awkward_names(phone, shell_source, tmp_path, private):
    awkward = ["it's $HOME.txt", "; echo hi", "nhật ký 日本.log", "-n"]
    if os.name != "nt":
        awkward += ["two\nlines", 'back\\slash"quote', "tail \n"]
    base = phone / APP
    inner = base / "my $folder's"
    inner.mkdir(parents=True)
    for name in awkward:
        (inner / name).write_bytes(RAW_BYTES)
    (base / "empty").mkdir()
    location = DeviceLocation("", APP) if private else DeviceLocation(base.as_posix())

    top = shell_source.list_folder(location, CancelToken())
    listing = shell_source.list_folder(location.child(inner.name), CancelToken())

    assert sorted(names(top)) == [("empty", "folder"), (inner.name, "folder")]
    assert shell_source.list_folder(location.child("empty"), CancelToken()).entries == ()
    assert sorted(names(listing)) == sorted((name, "file") for name in awkward)
    assert {entry.size for entry in listing.entries} == {len(RAW_BYTES)}
    for index, name in enumerate(awkward):
        target = tmp_path / f"copy{index}"
        copy(shell_source, location.child(inner.name).child(name), target)
        assert target.read_bytes() == RAW_BYTES


@needs_sh
@pytest.mark.parametrize("private", [False, True])
def test_a_real_shell_tells_failures_apart(phone, shell_source, tmp_path, private):
    base = phone / APP
    base.mkdir()
    (base / "file").write_bytes(b"x")
    location = DeviceLocation("", APP) if private else DeviceLocation(base.as_posix())

    with pytest.raises(ItemRefused, match="no such folder"):
        shell_source.list_folder(location.child("gone"), CancelToken())
    with pytest.raises(ItemRefused, match="not a folder"):
        shell_source.list_folder(location.child("file"), CancelToken())
    with pytest.raises(ItemRefused, match="no such file"):
        copy(shell_source, location.child("gone"), tmp_path / "copy")
    with pytest.raises(ItemRefused, match="not an ordinary file"):
        copy(shell_source, location, tmp_path / "copy")
    assert not (tmp_path / "copy").exists()


@needs_sh
@posix_only
def test_a_real_shell_refuses_locked_folders_links_and_pipes(phone, shell_source, tmp_path):
    root = DeviceLocation(phone.as_posix())
    (phone / "file").write_bytes(b"x")
    (phone / "link").symlink_to(phone / "file")
    os.mkfifo(phone / "pipe")
    (phone / "locked").mkdir()
    (phone / "locked").chmod(0)

    assert names(shell_source.list_folder(root, CancelToken())) == [
        ("locked", "folder"),
        ("file", "file"),
        ("link", "link"),
        ("pipe", "special"),
    ]
    for name in ("link", "pipe"):
        with pytest.raises(ItemRefused, match="not an ordinary file"):
            copy(shell_source, root.child(name), tmp_path / "copy")
    if os.geteuid() != 0:
        with pytest.raises(ItemRefused, match="refused to open this folder"):
            shell_source.list_folder(root.child("locked"), CancelToken())
    (phone / "locked").chmod(0o755)
