from __future__ import annotations

import errno
import inspect
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from zlog.core import device_files
from zlog.core.device_files import (
    CancelToken,
    CopyCancelled,
    CopyProgress,
    CopyResult,
    DeviceApps,
    DeviceFile,
    DeviceFileError,
    DeviceLocation,
    DevicePlace,
    DeviceToolMissing,
    FolderListing,
    ItemRefused,
    copy_to_pc,
    free_target,
    printable,
    safe_target,
)

RAW_BYTES = b"one\r\ntwo\n\x00\xff\xfe"
ROOT = DeviceLocation("/")


class Partly(dict):
    pass


class StandInSource:
    device_label = "Stand-in"
    places = (DevicePlace("all", "Everything", False),)
    takes_paths = True

    def __init__(self, tree: dict):
        self.tree = tree
        self.listed: list[str] = []
        self.copied: list[str] = []

    def list_apps(self, token: CancelToken) -> DeviceApps:
        return DeviceApps()

    def open_place(self, place: DevicePlace, app: str) -> DeviceLocation:
        return ROOT

    def locate(self, text: str) -> DeviceLocation:
        return DeviceLocation(text)

    def display_path(self, location: DeviceLocation) -> str:
        return location.path

    def list_folder(self, location: DeviceLocation, token: CancelToken) -> FolderListing:
        token.raise_if_cancelled()
        self.listed.append(location.path)
        found = self._find(location)
        if isinstance(found, Exception):
            raise found
        notice = "Some items here could not be read." if isinstance(found, Partly) else ""
        return FolderListing(self.entries(found), notice)

    def copy_file(self, location, target: Path, on_bytes, token: CancelToken) -> None:
        token.raise_if_cancelled()
        self.copied.append(location.path)
        contents = self._find(location)
        with target.open("xb") as file:
            for start in range(0, len(contents), 4):
                token.raise_if_cancelled()
                file.write(contents[start : start + 4])
                on_bytes(len(contents[start : start + 4]))

    def entries(self, folder: dict) -> tuple[DeviceFile, ...]:
        return tuple(self._entry(name, value) for name, value in folder.items())

    def _entry(self, name: str, value) -> DeviceFile:
        if isinstance(value, str):
            return DeviceFile(name, value)
        if isinstance(value, bytes):
            return DeviceFile(name, "file", len(value))
        return DeviceFile(name, "folder")

    def _find(self, location: DeviceLocation):
        found = self.tree
        for name in location.path.split("/")[1:]:
            found = found[name] if name else found
        return found


def copy_all(source: StandInSource, folder: Path, on_progress=None, token=None):
    return copy_to_pc(
        source,
        ROOT,
        source.entries(source.tree),
        folder,
        on_progress or (lambda _progress: None),
        token or CancelToken(),
    )


def on_pc(folder: Path) -> dict[str, bytes | None]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None
        for path in folder.rglob("*")
    }


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("log.txt", "log.txt"),
        ("nhật ký 日本.log", "nhật ký 日本.log"),
        (".hidden", ".hidden"),
        ('a<b>c:d"e\\f|g?h*i', "a_b_c_d_e_f_g_h_i"),
        ("two\nlines\x7f\x85", "two_lines__"),
        ("log. .", "log___"),
        ("...", "___"),
        (" ", "_"),
        ("..\\..\\x", ".._.._x"),
        ("C:\\Windows", "C__Windows"),
        ("log.txt:stream", "log.txt_stream"),
        ("CON", "_CON"),
        ("nul.txt", "_nul.txt"),
        ("Aux .tar.gz", "_Aux .tar.gz"),
        ("com1", "_com1"),
        ("LPT².log", "_LPT².log"),
        ("CONIN$", "_CONIN$"),
        ("console", "console"),
        ("com10", "com10"),
    ],
)
def test_names_windows_rejects_are_changed(tmp_path, name, expected):
    assert safe_target(tmp_path, name) == tmp_path / expected


@pytest.mark.parametrize("name", ["", ".", "..", "/", "../x", "a/b", "/etc/passwd", "a\0b"])
def test_names_that_try_to_leave_the_folder_are_refused(tmp_path, name):
    with pytest.raises(ItemRefused, match="can't be used"):
        safe_target(tmp_path, name)


def test_a_changed_name_still_fits_windows(tmp_path):
    name = "con." + "x" * 251

    assert len(safe_target(tmp_path, name).name) == 255


@pytest.mark.parametrize(
    ("name", "taken", "expected"),
    [
        ("log.txt", set(), "log.txt"),
        ("log.txt", {"log.txt"}, "log (2).txt"),
        ("Log.TXT", {"log.txt", "log (2).txt"}, "Log (3).TXT"),
        ("files", {"files"}, "files (2)"),
        (".profile", {".profile"}, ".profile (2)"),
        ("a" * 255, {"a" * 255}, "a" * 251 + " (2)"),
        ("😀" * 127, {"😀" * 127}, "😀" * 125 + " (2)"),
        ("a" * 251 + ".txt", {"a" * 251 + ".txt"}, "a" * 247 + " (2).txt"),
        ("a." + "b" * 253, {"a." + "b" * 253}, "a." + "b" * 249 + " (2)"),
    ],
)
def test_a_taken_name_gets_a_number(tmp_path, name, taken, expected):
    assert free_target(tmp_path / name, taken).name == expected


def test_a_name_already_on_the_pc_is_taken(tmp_path):
    (tmp_path / "log.txt").write_bytes(b"mine")
    (tmp_path / "log (2).txt").mkdir()

    assert free_target(tmp_path / "log.txt", set()).name == "log (3).txt"


def test_control_characters_never_reach_the_screen():
    assert printable("a\nb\x1b\u2028日") == "a\ufffdb\ufffd\ufffd日"


@pytest.mark.parametrize("code", [*range(0x202A, 0x202F), *range(0x2066, 0x206A)])
def test_a_name_can_not_reorder_what_is_shown(tmp_path, code):
    name = f"photo{chr(code)}gpj.exe"

    assert printable(name) == "photo\ufffdgpj.exe"
    assert safe_target(tmp_path, name).name == name


def test_ordinary_right_to_left_names_are_shown_as_they_are():
    names = "سلة التسوق.txt", "עגלה.log", "سلة\u200f\u200eab", "می\u200cخواهم"
    assert tuple(printable(name) for name in names) == names


def test_a_whole_folder_is_copied_byte_for_byte(tmp_path):
    source = StandInSource({"files": {"a.bin": RAW_BYTES, "empty": {}, "in": {"b": b""}}})

    result = copy_all(source, tmp_path)

    assert on_pc(tmp_path) == {
        "files": None,
        "files/a.bin": RAW_BYTES,
        "files/empty": None,
        "files/in": None,
        "files/in/b": b"",
    }
    assert result.saved == (tmp_path / "files" / "a.bin", tmp_path / "files" / "in" / "b")
    assert (result.files, result.renamed, result.problems) == (2, 0, ())
    assert (result.cancelled, result.stopped) == (False, "")


def test_hostile_names_write_nothing_outside_the_folder(tmp_path):
    chosen = tmp_path / "chosen"
    chosen.mkdir()
    source = StandInSource(
        {
            "..": {"evil": b"1"},
            "../evil": b"2",
            "/evil": b"3",
            "..\\..\\evil": b"4",
            "good": {"..": b"5", "C:\\evil": b"6"},
        }
    )

    result = copy_all(source, chosen)

    assert [path.name for path in tmp_path.iterdir()] == ["chosen"]
    assert on_pc(chosen) == {".._.._evil": b"4", "good": None, "good/C__evil": b"6"}
    assert len(result.problems) == 4
    assert result.renamed == 2
    assert source.listed == ["/good"]


def test_a_refused_folder_is_listed_and_not_created(tmp_path):
    source = StandInSource(
        {
            "files": {"secret": ItemRefused("The phone refused."), "a": b"1"},
            "part": Partly({"b": b"2"}),
        }
    )

    result = copy_all(source, tmp_path)

    assert on_pc(tmp_path) == {"files": None, "files/a": b"1", "part": None, "part/b": b"2"}
    assert result.problems[0] == "/files/secret: The phone refused."
    assert result.problems[1].startswith("/part: Some items in this folder could not be read")
    assert len(result.problems) == 2


def test_links_special_files_and_unreadable_names_are_skipped_and_listed(tmp_path):
    source = StandInSource({"l": "link", "s": "special", "u\n": "unreadable", "a": b"1"})

    result = copy_all(source, tmp_path)

    assert on_pc(tmp_path) == {"a": b"1"}
    assert source.copied == ["/a"]
    assert result.problems == (
        "/l: Links are not copied.",
        "/s: Special files are not copied.",
        "/u\ufffd: zLog can't read this name.",
    )


def test_a_clash_keeps_both(tmp_path):
    (tmp_path / "log.txt").write_bytes(b"mine")
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "x").write_bytes(b"mine too")
    source = StandInSource(
        {"log.txt": b"1", "files": {"x": b"2", "X": b"3", "a?": b"4", "a*": b"5"}}
    )

    result = copy_all(source, tmp_path)

    assert on_pc(tmp_path) == {
        "log.txt": b"mine",
        "files": None,
        "files/x": b"mine too",
        "log (2).txt": b"1",
        "files (2)": None,
        "files (2)/x": b"2",
        "files (2)/X (2)": b"3",
        "files (2)/a_": b"4",
        "files (2)/a_ (2)": b"5",
    }
    assert result.renamed == 5


def test_a_file_that_appears_during_the_copy_is_not_overwritten(tmp_path, monkeypatch):
    source = StandInSource({"log.txt": b"theirs"})
    copy_file = source.copy_file

    def slow_copy(*args):
        copy_file(*args)
        (tmp_path / "log.txt").write_bytes(b"mine")

    monkeypatch.setattr(source, "copy_file", slow_copy)

    copy_all(source, tmp_path)

    assert on_pc(tmp_path) == {"log.txt": b"mine", "log (2).txt": b"theirs"}


def test_progress_counts_first_and_never_passes_the_total(tmp_path):
    source = StandInSource({"grown": b"12345678", "b": b"1234"})
    entries = (DeviceFile("grown", "file", 5), DeviceFile("b", "file", 4))
    seen: list[CopyProgress] = []

    copy_to_pc(source, ROOT, entries, tmp_path, seen.append, CancelToken())

    counting = [step for step in seen if step.counting]
    copying = [step for step in seen if not step.counting]
    assert seen == counting + copying
    assert [step.files_found for step in counting] == [1, 2]
    assert [step.bytes_done for step in copying] == [0, 4, 5, 5, 9, 9]
    assert {step.bytes_total for step in copying} == {9}
    assert copying[-1].files_done == 2


def test_cancelling_mid_file_leaves_finished_files_and_no_part(tmp_path):
    source = StandInSource({"a": b"1234", "b": b"12345678", "c": b"1"})
    token = CancelToken()
    parts: list[str] = []

    def cancel_in_b(progress: CopyProgress) -> None:
        if progress.bytes_done == 8:
            parts.extend(path.name for path in tmp_path.glob("zlog-*.part"))
            token.cancel()

    result = copy_all(source, tmp_path, cancel_in_b, token)

    assert len(parts) == 1
    assert on_pc(tmp_path) == {"a": b"1234"}
    assert (result.cancelled, len(result.saved), result.files) == (True, 1, 3)


def test_cancelling_while_counting_creates_nothing(tmp_path):
    source = StandInSource({"files": {"a": b"1", "in": {"b": b"2"}}})
    token = CancelToken()

    result = copy_all(source, tmp_path, lambda _progress: token.cancel(), token)

    assert result.cancelled
    assert on_pc(tmp_path) == {}


def failing_on(source: StandInSource, path: str, failure: Exception):
    copy_file = source.copy_file

    def fail(location, target, on_bytes, token):
        copy_file(location, target, on_bytes, token)
        if location.path == path:
            raise failure

    return fail


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (OSError(errno.ENOSPC, "No space left on device"), "disk is full"),
        (DeviceFileError("The phone is no longer connected."), "no longer connected"),
        (DeviceToolMissing("adb was not found."), "adb was not found"),
    ],
)
def test_a_full_disk_or_lost_phone_stops_the_copy(tmp_path, monkeypatch, failure, message):
    source = StandInSource({"a": b"1", "b": b"2", "c": b"3"})
    monkeypatch.setattr(source, "copy_file", failing_on(source, "/b", failure))

    result = copy_all(source, tmp_path)

    assert message in result.stopped
    assert on_pc(tmp_path) == {"a": b"1"}
    assert source.copied == ["/a", "/b"]
    assert (len(result.saved), result.files, result.problems) == (1, 3, ())


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (ItemRefused("The phone refused."), "/b: The phone refused."),
        (PermissionError(errno.EACCES, "Denied"), "could not save the file: Denied"),
    ],
)
def test_one_failed_file_does_not_stop_the_rest(tmp_path, monkeypatch, failure, message):
    source = StandInSource({"a": b"1", "b": b"2", "c": b"3"})
    monkeypatch.setattr(source, "copy_file", failing_on(source, "/b", failure))

    result = copy_all(source, tmp_path)

    assert on_pc(tmp_path) == {"a": b"1", "c": b"3"}
    assert len(result.problems) == 1
    assert message in result.problems[0]
    assert result.stopped == ""


def test_a_folder_the_pc_can_not_create_is_listed_once(tmp_path, monkeypatch):
    source = StandInSource({"bad": {"a": b"1", "in": {"b": b"2"}}, "c": b"3"})
    claim = device_files._claim

    def refuse(target, taken, create):
        if target.name == "bad":
            raise PermissionError(errno.EACCES, "Denied")
        return claim(target, taken, create)

    monkeypatch.setattr(device_files, "_claim", refuse)

    result = copy_all(source, tmp_path)

    assert on_pc(tmp_path) == {"c": b"3"}
    assert len(result.problems) == 1
    assert "/bad: This PC could not create the folder" in result.problems[0]
    assert (len(result.saved), result.files) == (1, 3)


def test_a_cancel_that_breaks_the_source_is_still_a_cancel(tmp_path, monkeypatch):
    source = StandInSource({"a": b"1"})
    token = CancelToken()

    def broken(*_args):
        token.cancel()
        raise ItemRefused("The phone refused.")

    monkeypatch.setattr(source, "copy_file", broken)

    result = copy_all(source, tmp_path, token=token)

    assert result.cancelled
    assert result.problems == ()
    with pytest.raises(CopyCancelled):
        token.raise_if_cancelled()


APP = "com.example.shop"
APP_TREE = {
    "files": {"log.txt": RAW_BYTES, "in": {"b": b"2"}},
    "a.txt": b"12345678",
    "b.txt": b"1",
    "link": "link",
}


class PhoneStandIn(StandInSource):
    device_label = "PHONE1"
    places = (
        DevicePlace("private", "Private", True),
        DevicePlace("shared", "Shared", True),
        DevicePlace("storage", "Storage", False),
    )

    def __init__(self, tree=None, notice="", error=None, apps=("com.example.mail", APP)):
        super().__init__(APP_TREE if tree is None else tree)
        self.notice = notice
        self.error = error
        self.apps = DeviceApps(apps)
        self.apps_error: Exception | None = None
        self.held = ""
        self.reached = threading.Event()
        self.release = threading.Event()
        self.threads: set[int] = set()
        self.tokens: list[CancelToken] = []

    def hold(self, step: str) -> None:
        self.held = step
        self.reached.clear()
        self.release.clear()

    def _pass(self, step: str, token: CancelToken) -> None:
        self.threads.add(threading.get_ident())
        if step == self.held:
            self.tokens.append(token)
            self.reached.set()
            with token.attached(self.release.set):
                assert self.release.wait(10)
            token.raise_if_cancelled()

    def list_apps(self, token):
        self._pass("apps", token)
        if self.apps_error is not None:
            raise self.apps_error
        return self.apps

    def open_place(self, place, app):
        if app == "bad name":
            raise ItemRefused("That is not a package name.")
        if place.id == "private":
            return DeviceLocation("", app)
        return DeviceLocation(f"/sd/apps/{app}" if place.id == "shared" else "/sd")

    def locate(self, text):
        if not text.startswith("/"):
            raise ItemRefused("Type a full path.")
        if text.startswith("/private/"):
            _, _, app, *rest = text.split("/")
            return DeviceLocation("/".join(rest), app)
        return DeviceLocation(text)

    def display_path(self, location):
        if not location.app:
            return location.path
        return f"/private/{location.app}/{location.path}".rstrip("/")

    def list_folder(self, location, token):
        path = self.display_path(location)
        self.listed.append(path)
        self._pass(path, token)
        if self.error is not None:
            raise self.error
        return FolderListing(self.entries(self._find(location)), self.notice)

    def copy_file(self, location, target, on_bytes, token):
        contents = self._find(location)
        with target.open("xb") as file:
            file.write(contents[: len(contents) // 2])
            file.flush()
            on_bytes(len(contents) // 2)
            self._pass(f"copy {location.path}", token)
            file.write(contents[len(contents) // 2 :])

    def _find(self, location):
        found = self.tree
        for name in filter(None, location.path.split("/")):
            if name not in ("sd", "apps", APP):
                found = found[name]
        return found


def wait_for(qapp, condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        qapp.processEvents()


@pytest.fixture
def open_explorer(qapp):
    from zlog.ui import file_explorer as fe

    opened = []

    def build(source, app=APP, open_log=None, settle=True):
        explorer = fe.FileExplorer(source, app, open_log)
        explorer.show()
        opened.append(explorer)
        if settle:
            settled(qapp, explorer)
        return explorer

    yield build
    for explorer in opened:
        explorer.close()
    fe.stop_file_jobs()
    wait_for(qapp, lambda: not fe._live_jobs)


@pytest.fixture
def pc_folder(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    folder = tmp_path / "pc"
    folder.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_args: str(folder))
    return folder


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    from zlog.core.devices import Device
    from zlog.ui import file_explorer as fe
    from zlog.ui import main_window as mw

    sources = []

    def build(serial, adb_path):
        source = PhoneStandIn()
        source.device_label = serial
        sources.append(source)
        return source

    monkeypatch.setattr(mw.MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(mw, "AdbDeviceFileSource", build)
    window = mw.MainWindow()
    window._populate_devices([Device("PHONE1", "device"), Device("PHONE2", "device")])
    window.device_box.setCurrentIndex(window.device_box.findData("PHONE1"))
    window.sources = sources
    yield window
    if window._file_explorer is not None:
        window._file_explorer.close()
    fe.stop_file_jobs()
    wait_for(qapp, lambda: not fe._live_jobs)


def settled(qapp, explorer):
    wait_for(qapp, lambda: explorer._listing_job is None and explorer._apps_job is None)
    return explorer


def names(explorer) -> list[str]:
    return [explorer.model.entry(row).name for row in range(explorer.model.rowCount())]


def select(explorer, *wanted) -> None:
    from PySide6.QtCore import QItemSelectionModel

    explorer.table.clearSelection()
    for row, name in enumerate(names(explorer)):
        if name in wanted:
            explorer.table.selectionModel().select(
                explorer.model.index(row, 0),
                QItemSelectionModel.Select | QItemSelectionModel.Rows,
            )


def shown(label) -> str:
    return label.text().replace("\u200b", "")


def copied(qapp, explorer, *wanted):
    select(explorer, *wanted)
    explorer.copy_btn.click()
    wait_for(qapp, lambda: not explorer.is_copying)
    return explorer


def test_an_apps_files_are_listed_and_folders_open(qapp, open_explorer):
    explorer = open_explorer(PhoneStandIn())

    assert explorer.windowTitle() == "Device Files: PHONE1"
    assert names(explorer) == ["files", "a.txt", "b.txt", "link"]
    assert explorer.path_edit.text() == f"/private/{APP}"
    assert not explorer.up_btn.isEnabled()
    assert not explorer.message.isVisible()
    assert explorer.focusWidget() is explorer.table

    explorer.table.doubleClicked.emit(explorer.model.index(0, 0))
    settled(qapp, explorer)
    assert names(explorer) == ["in", "log.txt"]
    assert explorer.path_edit.text() == f"/private/{APP}/files"
    explorer.up_btn.click()
    assert names(settled(qapp, explorer)) == ["files", "a.txt", "b.txt", "link"]


def test_the_place_the_app_and_the_path_follow_what_is_shown(qapp, open_explorer):
    source = PhoneStandIn(apps=("com.example.mail",))
    explorer = open_explorer(source)
    assert explorer.app_box.currentText() == APP
    assert explorer.app_box.itemText(0) == "com.example.mail"

    explorer.place_box.setCurrentIndex(2)
    explorer.place_box.activated.emit(2)
    settled(qapp, explorer)
    assert explorer.path_edit.text() == "/sd"
    assert not explorer.app_box.isVisible()

    def go(path):
        explorer.path_edit.setText(path)
        explorer.path_edit.textEdited.emit(path)
        explorer.path_edit.returnPressed.emit()
        settled(qapp, explorer)
        return explorer.place_box.currentText(), explorer.app_box.isVisible()

    assert go(f"/sd/apps/{APP}/files") == ("Shared", True)
    assert go(f"/private/{APP}/files") == ("Private", True)
    assert names(explorer) == ["in", "log.txt"]
    assert go("/files") == ("", False)
    assert go("/sd/files") == ("Storage", False)
    explorer.up_btn.click()
    settled(qapp, explorer)
    explorer.up_btn.click()
    settled(qapp, explorer)
    assert (explorer.path_edit.text(), explorer.place_box.currentText()) == ("/", "")


def test_a_bad_typed_path_or_app_says_so_and_keeps_the_text(qapp, open_explorer):
    explorer = open_explorer(PhoneStandIn())

    explorer.path_edit.setText("nope")
    explorer.path_edit.textEdited.emit("nope")
    explorer.path_edit.returnPressed.emit()
    assert shown(explorer.message) == "Type a full path."
    assert explorer.path_edit.text() == "nope"
    assert names(explorer) == []
    assert not explorer.up_btn.isEnabled()

    explorer.app_box.setEditText("bad name")
    explorer.app_box.lineEdit().returnPressed.emit()
    assert shown(explorer.message) == "That is not a package name."
    assert explorer.app_box.currentText() == "bad name"


def test_a_path_with_a_newline_survives_a_refresh(qapp, open_explorer):
    source = PhoneStandIn({"a\nb": {"c": b"1"}})
    explorer = open_explorer(source)
    explorer.table.doubleClicked.emit(explorer.model.index(0, 0))
    settled(qapp, explorer)
    assert explorer.path_edit.text() == f"/private/{APP}/a\ufffdb"

    explorer.refresh_btn.click()

    assert names(settled(qapp, explorer)) == ["c"]
    assert source.listed[-1] == f"/private/{APP}/a\nb"


def test_no_app_empty_refused_and_partly_read_each_say_so(qapp, open_explorer):
    no_app = open_explorer(PhoneStandIn(), app="")
    assert shown(no_app.message) == "Choose an app to see its files, or look in Storage."
    assert no_app.source.listed == []

    empty = open_explorer(PhoneStandIn({}))
    assert shown(empty.message) == "This folder is empty."
    assert empty.message.isVisible()

    refused = open_explorer(PhoneStandIn(error=ItemRefused("The phone refused.")))
    assert shown(refused.message) == "The phone refused."

    lost = open_explorer(PhoneStandIn(error=DeviceFileError("Reconnect it.")))
    assert shown(lost.message) == "Reconnect it."
    lost.source.error = None
    lost.refresh_btn.click()
    assert names(settled(qapp, lost))

    partly = open_explorer(PhoneStandIn(notice="This list is incomplete."))
    assert names(partly)
    assert shown(partly.status) == "This list is incomplete."
    partly.source.notice = ""
    partly.refresh_btn.click()
    settled(qapp, partly)
    assert partly.status.text() == ""


def test_a_failed_app_list_says_so_and_refresh_reads_it_again(qapp, open_explorer):
    source = PhoneStandIn()
    source.apps_error = DeviceFileError("Reconnect it.")
    explorer = open_explorer(source)
    assert shown(explorer.status) == "Reconnect it."

    source.apps_error = None
    explorer.refresh_btn.click()
    settled(qapp, explorer)

    assert explorer.status.text() == ""
    assert explorer.app_box.count() == 2
    assert explorer.app_box.currentText() == APP


def test_the_window_stays_responsive_while_listing_and_copying(qapp, open_explorer, pc_folder):
    from PySide6.QtCore import QTimer

    source = PhoneStandIn()
    source.hold(f"/private/{APP}")
    explorer = open_explorer(source, settle=False)
    fired = []
    QTimer.singleShot(0, lambda: fired.append(source.release.is_set()))
    wait_for(qapp, lambda: fired and source.reached.is_set())
    assert fired == [False]
    assert shown(explorer.message) == f"Reading /private/{APP}…"
    source.release.set()
    settled(qapp, explorer)

    source.hold("copy a.txt")
    select(explorer, "a.txt", "files")
    explorer.copy_btn.click()
    assert shown(explorer.status) == "Looking through folders…"
    QTimer.singleShot(0, lambda: fired.append(source.release.is_set()))
    wait_for(qapp, lambda: len(fired) == 2 and source.reached.is_set())
    assert fired == [False, False]
    assert explorer.is_copying
    assert explorer.copy_btn.text() == "Cancel"
    assert explorer.progress.isVisible()
    for widget in (explorer.place_box, explorer.app_box, explorer.path_edit, explorer.refresh_btn):
        assert not widget.isEnabled()
    listed = list(source.listed)
    explorer.table.doubleClicked.emit(explorer.model.index(0, 0))
    assert source.listed == listed
    source.release.set()
    wait_for(qapp, lambda: not explorer.is_copying)

    assert shown(explorer.status) == "Copied 3 files to pc."
    assert not explorer.progress.isVisible()
    assert explorer.refresh_btn.isEnabled()
    assert on_pc(pc_folder)["files/log.txt"] == RAW_BYTES
    assert threading.get_ident() not in source.threads


def test_opening_another_folder_cancels_the_listing_and_ignores_its_result(qapp, open_explorer):
    source = PhoneStandIn()
    explorer = open_explorer(source)
    source.hold(f"/private/{APP}/files")
    explorer._open(DeviceLocation("files", APP))
    assert source.reached.wait(10)
    stale = explorer._listing_job

    explorer._open(DeviceLocation("files/in", APP))
    with pytest.raises(CopyCancelled):
        source.tokens[0].raise_if_cancelled()
    settled(qapp, explorer)
    assert names(explorer) == ["b"]

    stale.succeeded.emit(stale, None)
    explorer._on_list_failed(stale, "late", False)
    assert names(explorer) == ["b"]
    assert not explorer.message.isVisible()


def test_a_listing_already_running_is_not_started_twice(qapp, open_explorer):
    source = PhoneStandIn()
    source.hold(f"/private/{APP}")
    explorer = open_explorer(source, settle=False)
    explorer.app_box.textActivated.emit(APP)
    explorer.app_box.lineEdit().returnPressed.emit()
    source.release.set()
    settled(qapp, explorer)
    assert source.listed == [f"/private/{APP}"]


def test_one_copied_file_can_be_opened(qapp, open_explorer, pc_folder):
    opened = []
    explorer = open_explorer(PhoneStandIn(), open_log=opened.append)
    assert not explorer.open_btn.isVisible()

    copied(qapp, explorer, "a.txt")
    assert (pc_folder / "a.txt").read_bytes() == b"12345678"
    assert opened == []
    explorer.open_btn.click()
    assert opened == [str(pc_folder / "a.txt")]

    copied(qapp, explorer, "a.txt", "b.txt")
    assert not explorer.open_btn.isVisible()
    assert shown(explorer.status) == ("Copied 2 files to pc. 1 item was saved under another name.")


def test_items_that_were_not_copied_are_listed(qapp, open_explorer, pc_folder, monkeypatch):
    from zlog.ui import file_explorer as fe

    explorer = open_explorer(PhoneStandIn())
    copied(qapp, explorer, "a.txt", "link")
    assert shown(explorer.status) == "Copied 1 file. 1 item was not copied; see the list."
    assert explorer.problem_list.isVisible()
    assert explorer.problem_list.toPlainText() == f"/private/{APP}/link: Links are not copied."

    monkeypatch.setattr(fe, "_MAX_PROBLEMS", 2)
    explorer._show_problems(["a", "b", "c", "d"])
    assert explorer.problem_list.toPlainText() == "a\nb\n… and 2 more."

    copied(qapp, explorer, "b.txt")
    assert not explorer.problem_list.isVisible()


def test_a_lost_phone_says_how_much_was_copied(qapp, open_explorer, pc_folder, monkeypatch):
    source = PhoneStandIn()
    copy_file = source.copy_file

    def lose_the_phone(location, *args):
        if location.path == "b.txt":
            raise DeviceFileError("Reconnect it.")
        copy_file(location, *args)

    monkeypatch.setattr(source, "copy_file", lose_the_phone)
    explorer = open_explorer(source)
    copied(qapp, explorer, "a.txt", "b.txt")

    assert shown(explorer.status) == "Reconnect it. 1 of 2 files were copied."
    assert on_pc(pc_folder) == {"a.txt": b"12345678"}


@pytest.mark.parametrize("repeat", [1, 3])
def test_a_long_result_fits_at_the_smallest_size(qapp, open_explorer, tmp_path, repeat):
    from zlog.ui import file_explorer as fe

    explorer = open_explorer(PhoneStandIn(), open_log=lambda _path: None)
    explorer._pc_folder = str(tmp_path)
    explorer._copy_job = job = fe._FileJob(lambda _job: None)
    stopped = "The phone is no longer connected. Reconnect it, then press Refresh. " * repeat
    result = CopyResult(
        saved=(tmp_path / "a (2).txt",),
        files=40,
        renamed=1,
        problems=("/a: Refused.", "/b: Refused."),
        stopped=stopped.strip(),
    )
    explorer._on_copied(job, result)
    fe._live_jobs.discard(job)

    def fits():
        status = explorer.status
        return (
            status.height() >= status.heightForWidth(status.width())
            and status.geometry().top() > explorer.problem_list.geometry().bottom()
            and explorer.rect().contains(status.geometry())
        )

    assert explorer.open_btn.isVisible()
    for _ in range(3):
        explorer.resize(1, 1)
        qapp.processEvents()
    assert fits()
    explorer.resize(explorer.width() + 200, explorer.height())
    qapp.processEvents()
    assert fits()
    smallest = explorer.minimumSizeHint().height()
    explorer._end_copy("Short.")
    qapp.processEvents()
    assert explorer.minimumSizeHint().height() < smallest


def test_an_unexpected_failure_does_not_claim_nothing_was_copied(
    qapp, open_explorer, pc_folder, monkeypatch
):
    source = PhoneStandIn()
    monkeypatch.setattr(source, "copy_file", failing_on(source, "b.txt", RuntimeError("boom")))
    explorer = open_explorer(source)

    copied(qapp, explorer, "a.txt", "b.txt")

    assert on_pc(pc_folder) == {"a.txt": b"12345678"}
    assert "boom" in shown(explorer.status)
    assert "No files were copied" not in shown(explorer.status)
    assert "Files that were already copied are kept." in shown(explorer.status)


def test_a_missing_tool_says_nothing_was_copied(qapp, open_explorer, pc_folder, monkeypatch):
    source = PhoneStandIn()
    missing = DeviceToolMissing("adb was not found.")
    monkeypatch.setattr(source, "copy_file", failing_on(source, "a.txt", missing))
    explorer = open_explorer(source)

    copied(qapp, explorer, "a.txt")

    assert on_pc(pc_folder) == {}
    assert shown(explorer.status) == "adb was not found. No files were copied."


def test_choosing_no_pc_folder_copies_nothing(qapp, open_explorer, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_args: "")
    explorer = open_explorer(PhoneStandIn())
    select(explorer, "a.txt")
    explorer.copy_btn.click()
    assert not explorer.is_copying
    assert explorer.status.text() == ""


def start_held_copy(explorer):
    source = explorer.source
    source.hold("copy b.txt")
    select(explorer, "a.txt", "b.txt")
    explorer.copy_btn.click()
    assert source.reached.wait(10)
    return source


def test_cancelling_a_copy_leaves_finished_files_only(qapp, open_explorer, pc_folder):
    explorer = open_explorer(PhoneStandIn())
    start_held_copy(explorer)
    assert len(list(pc_folder.glob("*.part"))) == 1

    explorer.copy_btn.setFocus()
    explorer.copy_btn.click()
    assert explorer.copy_btn.text() == "Cancelling…"
    assert not explorer.copy_btn.isEnabled()
    assert explorer.focusWidget() is explorer.table
    wait_for(qapp, lambda: not explorer.is_copying)

    assert shown(explorer.status) == "Cancelled. 1 of 2 files were copied."
    assert on_pc(pc_folder) == {"a.txt": b"12345678"}
    assert explorer.copy_btn.text() == "Copy to PC…"
    explorer.refresh_btn.click()
    assert names(settled(qapp, explorer))


def test_escape_cancels_the_copy_first_and_then_closes(qapp, open_explorer, pc_folder):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    explorer = open_explorer(PhoneStandIn())
    start_held_copy(explorer)
    QTest.keyClick(explorer.table, Qt.Key_Escape)
    assert explorer.isVisible()
    assert explorer.is_copying
    QTest.keyClick(explorer.table, Qt.Key_Escape)
    assert not explorer.isVisible()
    assert not explorer.is_copying


def test_closing_mid_copy_stops_it_and_leaves_no_partial_file(qapp, open_explorer, pc_folder):
    from zlog.ui import file_explorer as fe

    explorer = open_explorer(PhoneStandIn())
    start_held_copy(explorer)
    job = explorer._copy_job

    explorer.close_btn.click()
    assert not explorer.isVisible()
    fe.stop_file_jobs()

    assert job.isFinished()
    assert on_pc(pc_folder) == {"a.txt": b"12345678"}
    explorer._on_copied(job, None)
    assert explorer._outcome == ""


def test_stopping_jobs_leaves_a_window_that_is_still_open_alone(qapp, open_explorer):
    from zlog.ui import file_explorer as fe

    source = PhoneStandIn()
    source.hold(f"/private/{APP}")
    explorer = open_explorer(source, settle=False)
    assert source.reached.wait(10)
    fe.stop_file_jobs()
    assert not source.release.is_set()
    source.release.set()
    assert names(settled(qapp, explorer))


def test_progress_reaches_the_window_about_ten_times_a_second(qapp):
    from zlog.ui import file_explorer as fe

    job = fe._FileJob(lambda _job: None)
    seen = []
    job.progressed.connect(lambda _job, progress: seen.append(progress))
    started = time.monotonic()
    for number in range(20_000):
        job.report(CopyProgress(counting=number < 10_000, files_found=number))
    limit = 3 + (time.monotonic() - started) / fe._REPORT_SECONDS
    fe._live_jobs.discard(job)

    assert 2 <= len(seen) <= limit
    assert {progress.counting for progress in seen} == {True, False}


@pytest.mark.parametrize(
    ("progress", "text", "step"),
    [
        (CopyProgress(True, 1), "Looking through folders… 1 file found", 0),
        (
            CopyProgress(False, 40, 12, 3 << 30, 6 << 30),
            "Copying: 12 of 40 files, 3.0 GB of 6.0 GB",
            500,
        ),
        (CopyProgress(False, 4, 1, 0, 0), "Copying: 1 of 4 files, 0 B of 0 B", 250),
        (CopyProgress(False, 0), "Copying: 0 of 0 files, 0 B of 0 B", 0),
    ],
)
def test_progress_text_and_bar(progress, text, step):
    from zlog.ui import file_explorer as fe

    assert fe._progress_text(progress) == text
    assert fe._progress_step(progress) == step


def test_sorting_keeps_folders_first_and_the_selection(qapp, open_explorer):
    from PySide6.QtCore import Qt

    explorer = open_explorer(PhoneStandIn({"z": {}, "y": {}, "big": b"123", "small": b"1"}))
    assert names(explorer) == ["y", "z", "big", "small"]
    select(explorer, "small")

    explorer.table.sortByColumn(2, Qt.AscendingOrder)
    assert names(explorer) == ["y", "z", "small", "big"]
    assert [entry.name for entry in explorer._chosen()] == ["small"]
    explorer.table.sortByColumn(0, Qt.DescendingOrder)
    assert names(explorer) == ["z", "y", "small", "big"]
    explorer.refresh_btn.click()
    assert names(settled(qapp, explorer)) == ["z", "y", "small", "big"]


def test_fifty_thousand_entries_load_without_a_row_by_row_build(qapp, open_explorer, monkeypatch):
    from zlog.ui import file_explorer as fe

    asked = []
    data = fe._FolderModel.data

    def counted(self, index, role=0):
        asked.append(index.row())
        return data(self, index, role)

    monkeypatch.setattr(fe._FolderModel, "data", counted)
    explorer = open_explorer(PhoneStandIn({f"file-{n}": b"" for n in range(50_000)}))
    qapp.processEvents()

    assert explorer.model.rowCount() == 50_000
    assert max(asked, default=0) < 200


def test_device_text_is_shown_literally(qapp, open_explorer):
    from PySide6.QtCore import Qt

    explorer = open_explorer(PhoneStandIn({"<b>x</b>\n": b"1"}))
    index = explorer.model.index(0, 0)
    assert explorer.model.data(index) == "<b>x</b>\ufffd"
    assert "&lt;b&gt;x&lt;/b&gt;" in explorer.model.data(index, Qt.ToolTipRole)
    assert explorer.status.textFormat() == Qt.PlainText
    assert explorer.message.textFormat() == Qt.PlainText


def test_keyboard_only_use(qapp, open_explorer, pc_folder):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    source = PhoneStandIn()
    explorer = open_explorer(source)
    explorer.activateWindow()
    table = explorer.table

    QTest.keyClick(table, Qt.Key_Return)
    settled(qapp, explorer)
    assert explorer.path_edit.text() == f"/private/{APP}/files"
    assert explorer.focusWidget() is table
    assert explorer._chosen() == ()
    QTest.keyClick(table, Qt.Key_Down)
    assert [entry.name for entry in explorer._chosen()] == ["log.txt"]
    QTest.keyClick(table, Qt.Key_Backspace)
    settled(qapp, explorer)
    assert explorer.path_edit.text() == f"/private/{APP}"

    select(explorer, "a.txt")
    explorer.path_edit.setFocus()
    QTest.keyClick(explorer.path_edit, Qt.Key_Return)
    settled(qapp, explorer)
    explorer.app_box.setFocus()
    select(explorer, "a.txt")
    QTest.keyClick(explorer.app_box, Qt.Key_Return)
    settled(qapp, explorer)
    assert on_pc(pc_folder) == {}

    table.setFocus()
    select(explorer, "a.txt")
    QTest.keyClick(table, Qt.Key_Return)
    wait_for(qapp, lambda: not explorer.is_copying)
    assert on_pc(pc_folder) == {"a.txt": b"12345678"}

    reached = []
    explorer.place_box.setFocus()
    for _ in range(7):
        reached.append(explorer.focusWidget())
        QTest.keyClick(explorer.focusWidget(), Qt.Key_Tab)
    assert reached == [
        explorer.place_box,
        explorer.app_box,
        explorer.path_edit,
        explorer.refresh_btn,
        explorer.table,
        explorer.copy_btn,
        explorer.close_btn,
    ]


def test_a_source_without_paths_or_apps_hides_those_controls(qapp, open_explorer):
    class Plain(PhoneStandIn):
        takes_paths = False
        places = (DevicePlace("storage", "Storage", False),)

    explorer = open_explorer(Plain())
    assert not explorer.path_edit.isVisible()
    assert not explorer.app_box.isVisible()
    assert explorer.up_btn.isVisible()
    assert names(explorer)


def test_the_explorer_does_not_depend_on_adb():
    from zlog.ui import file_explorer as fe

    assert "zlog.adb" not in inspect.getsource(fe)


def test_no_device_says_to_select_one(window):
    window.device_box.clear()
    window._show_device_files()
    assert window.statusBar().currentMessage() == "Select a device first to browse its files."
    assert window._file_explorer is None


def test_the_palette_lists_device_files(window):
    commands = dict(window._all_commands())
    assert commands["Device Files"] is window.device_files_act


def test_the_action_opens_raises_and_replaces_the_window(qapp, window):
    window.package_box.setEditText(APP)
    window.device_files_act.trigger()
    first = window._file_explorer
    assert first.app_box.currentText() == APP
    assert not first.isModal()
    window.device_files_act.trigger()
    assert window._file_explorer is first

    window.package_box.setEditText("not a package")
    window.device_box.setCurrentIndex(window.device_box.findData("PHONE2"))
    window.device_files_act.trigger()
    second = window._file_explorer
    assert second is not first
    assert second.source.device_label == "PHONE2"
    assert second.app_box.currentText() == ""
    second.close()
    assert window._file_explorer is None


def test_a_running_copy_keeps_the_window_of_the_other_phone(qapp, window, pc_folder):
    window.package_box.setEditText(APP)
    window.device_files_act.trigger()
    explorer = settled(qapp, window._file_explorer)
    source = start_held_copy(explorer)

    window.device_box.setCurrentIndex(window.device_box.findData("PHONE2"))
    window.device_files_act.trigger()
    assert window._file_explorer is explorer
    assert explorer.is_copying
    assert "Still copying files from PHONE1." in window.statusBar().currentMessage()
    source.release.set()
    wait_for(qapp, lambda: not explorer.is_copying)


def test_closing_zlog_mid_copy_leaves_no_partial_file(qapp, window, pc_folder):
    from zlog.ui import file_explorer as fe

    window.package_box.setEditText(APP)
    window.device_files_act.trigger()
    explorer = settled(qapp, window._file_explorer)
    start_held_copy(explorer)
    job = explorer._copy_job

    window.close()

    assert job.isFinished()
    assert window._file_explorer is None
    assert on_pc(pc_folder) == {"a.txt": b"12345678"}
    wait_for(qapp, lambda: not fe._live_jobs)


def test_a_missing_adb_offers_to_fetch_it(qapp, window, monkeypatch):
    offers = []
    monkeypatch.setattr(window, "_maybe_offer_adb_setup", lambda: offers.append(1))
    window.package_box.setEditText(APP)
    window.device_files_act.trigger()
    explorer = settled(qapp, window._file_explorer)
    assert offers == []

    explorer.source.error = DeviceToolMissing("adb was not found.")
    explorer.refresh_btn.click()
    settled(qapp, explorer)

    assert offers == [1]
    assert window._adb_missing is True
    assert shown(explorer.message) == "adb was not found."


def test_refresh_uses_an_adb_that_became_available(qapp, tmp_path, monkeypatch):
    from zlog.adb import device_files as adb_files
    from zlog.core.devices import Device
    from zlog.ui import file_explorer as fe
    from zlog.ui import main_window as mw

    started = []

    def popen(command, **_kwargs):
        started.append(command[0])
        if command[0] != "new-adb":
            raise FileNotFoundError(command[0])
        marker = command[-1].split()[-2]
        body = b"" if "pm list" in command[-1] else b"81a4 5 1798700000 ./log.txt\n"
        reply = body + f"\n{marker} 0\n".encode()
        return subprocess.Popen(
            [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({reply!r})"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    monkeypatch.setattr(mw.MainWindow, "_settings_path", lambda self: tmp_path / "s.json")
    monkeypatch.setattr(mw.MainWindow, "_maybe_offer_adb_setup", lambda self: None)
    fake = SimpleNamespace(
        Popen=popen,
        DEVNULL=subprocess.DEVNULL,
        PIPE=subprocess.PIPE,
        TimeoutExpired=subprocess.TimeoutExpired,
    )
    monkeypatch.setattr(adb_files, "subprocess", fake)
    window = mw.MainWindow()
    window._populate_devices([Device("PHONE1", "device")])
    window._adb_path_setting = "old-adb"
    window.package_box.setEditText(APP)
    window.device_files_act.trigger()
    explorer = settled(qapp, window._file_explorer)
    assert window._adb_missing is True

    window._adb_path_setting = "new-adb"
    window._set_adb_missing(False)
    window.device_files_act.trigger()
    assert window._file_explorer is explorer
    explorer.refresh_btn.click()
    settled(qapp, explorer)

    assert set(started) == {"old-adb", "new-adb"}
    assert names(explorer) == ["log.txt"]
    assert window._adb_missing is False
    explorer.close()
    wait_for(qapp, lambda: not fe._live_jobs)


def test_a_copied_log_opens_in_a_tab(qapp, window, pc_folder):
    window.package_box.setEditText(APP)
    window.device_files_act.trigger()
    explorer = settled(qapp, window._file_explorer)
    copied(qapp, explorer, "a.txt")
    explorer.open_btn.click()
    assert window._active.file_path == str(pc_folder / "a.txt")
    assert window.model.rowCount() == 1


def test_the_progress_bar_is_styled_in_every_theme():
    from zlog.ui.theme import THEMES, build_stylesheet

    for theme in THEMES.values():
        rules = [line for line in build_stylesheet(theme).splitlines() if "QProgressBar" in line]
        assert [rule.split(" ")[0] for rule in rules] == [
            "QProgressBar#copyProgress",
            "QProgressBar#copyProgress::chunk",
        ]
        assert theme.window in rules[0]
        assert theme.accent in rules[1]
