from __future__ import annotations

import html
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QItemSelectionModel,
    QModelIndex,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QKeySequence,
    QShortcut,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
)

from zlog.core.applog import get_logger
from zlog.core.device_files import (
    CancelToken,
    CopyCancelled,
    CopyProgress,
    CopyResult,
    DeviceApps,
    DeviceFile,
    DeviceFileError,
    DeviceFileSource,
    DeviceLocation,
    DeviceToolMissing,
    FolderListing,
    copy_to_pc,
    printable,
)
from zlog.ui.theme import SPACING_MD, SPACING_SM

_log = get_logger()

_COLUMNS = ("Name", "Type", "Size", "Modified")
_NAME_COLUMN, _TYPE_COLUMN, _SIZE_COLUMN, _MODIFIED_COLUMN = range(4)
_COLUMN_SAMPLES = {
    _TYPE_COLUMN: "Unreadable name",
    _SIZE_COLUMN: "1000.0 MB",
    _MODIFIED_COLUMN: "0000-00-00 00:00",
}
_KIND_LABELS = {
    "folder": "Folder",
    "file": "File",
    "link": "Link",
    "special": "Special",
    "unreadable": "Unreadable name",
}
_OPENABLE = ("folder", "link")
_STOP_WAIT_MS = 3000
_REPORT_SECONDS = 0.1
_PROGRESS_STEPS = 1000
_MAX_PROBLEMS = 1000
_PROBLEM_LINES = 5
_APP_CHARS = 24
_STATUS_CHARS = 32
_LONG_RUN = re.compile(r"\S{40}")

_EMPTY_MESSAGE = "This folder is empty."
_KEPT_MESSAGE = "Files that were already copied are kept."
_LOOKING_MESSAGE = "Looking through folders…"

_live_jobs: set[_FileJob] = set()


class _FileJob(QThread):
    succeeded = Signal(object, object)
    failed = Signal(object, str, bool)
    progressed = Signal(object, object)

    def __init__(self, call: Callable[[_FileJob], object]):
        super().__init__()
        self._call = call
        self._last: CopyProgress | None = None
        self._reported_at = 0.0
        self.token = CancelToken()
        self.cancelled = False
        self.finished.connect(self._retire)
        _live_jobs.add(self)

    def run(self) -> None:
        try:
            result = self._call(self)
        except CopyCancelled:
            return
        except DeviceFileError as exc:
            self.failed.emit(self, str(exc), isinstance(exc, DeviceToolMissing))
        except Exception as exc:
            _log.exception("Device file source failed")
            self.failed.emit(self, f"The phone's files could not be read: {exc}", False)
        else:
            self.succeeded.emit(self, result)

    def report(self, progress: CopyProgress) -> None:
        now = time.monotonic()
        same_phase = self._last is not None and self._last.counting == progress.counting
        if same_phase and now - self._reported_at < _REPORT_SECONDS:
            return
        self._last = progress
        self._reported_at = now
        self.progressed.emit(self, progress)

    def cancel(self) -> None:
        self.cancelled = True
        self.token.cancel()

    def _retire(self) -> None:
        self.wait()
        QTimer.singleShot(0, partial(_live_jobs.discard, self))


def stop_file_jobs() -> None:
    for job in [job for job in _live_jobs if job.cancelled]:
        job.wait(_STOP_WAIT_MS)


@dataclass(frozen=True, slots=True)
class _SortedFolder:
    entries: tuple[DeviceFile, ...] = ()
    orders: tuple[tuple[list[int], list[int]], ...] = (([], []),) * len(_COLUMNS)
    notice: str = ""

    @classmethod
    def of(cls, listing: FolderListing) -> _SortedFolder:
        entries = listing.entries
        by_name = sorted(
            range(len(entries)), key=lambda at: (entries[at].name.casefold(), entries[at].name)
        )
        keys = (
            None,
            lambda at: _KIND_LABELS[entries[at].kind],
            lambda at: entries[at].size,
            lambda at: entries[at].modified,
        )
        orders = []
        for key in keys:
            order = sorted(by_name, key=key) if key else by_name
            folders = [at for at in order if entries[at].kind == "folder"]
            others = [at for at in order if entries[at].kind != "folder"]
            orders.append((folders, others))
        return cls(entries, tuple(orders), listing.notice)

    def rows(self, column: int, descending: bool) -> list[int]:
        folders, others = self.orders[column]
        return folders[::-1] + others[::-1] if descending else folders + others


class _FolderModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._folder = _SortedFolder()
        self._rows: list[int] = []
        self._column = _NAME_COLUMN
        self._descending = False

    def show_folder(self, folder: _SortedFolder) -> None:
        self.beginResetModel()
        self._folder = folder
        self._rows = folder.rows(self._column, self._descending)
        self.endResetModel()

    def entry(self, row: int) -> DeviceFile:
        return self._folder.entries[self._rows[row]]

    def rowCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._rows)

    def columnCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(_COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return _COLUMNS[section]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        entry = self.entry(index.row())
        column = index.column()
        if role == Qt.DisplayRole:
            return _cell_text(entry, column)
        if role == Qt.ToolTipRole and column == _NAME_COLUMN:
            return f"<qt>{html.escape(printable(entry.name))}</qt>"
        if role == Qt.TextAlignmentRole and column == _SIZE_COLUMN:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def sort(self, column, order=Qt.AscendingOrder) -> None:
        self.layoutAboutToBeChanged.emit()
        before = self._rows
        self._column = max(column, 0)
        self._descending = order == Qt.DescendingOrder
        self._rows = self._folder.rows(self._column, self._descending)
        row_of = [0] * len(self._rows)
        for row, at in enumerate(self._rows):
            row_of[at] = row
        kept = self.persistentIndexList()
        moved = [self.index(row_of[before[old.row()]], old.column()) for old in kept]
        self.changePersistentIndexList(kept, moved)
        self.layoutChanged.emit()


class _WrappedLabel(QLabel):
    def setText(self, text: str) -> None:
        super().setText(text)
        self._fit_height()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_height()

    def _fit_height(self) -> None:
        self.setMinimumHeight(0)
        self.setMinimumHeight(max(self.heightForWidth(self.width()), 0))


class FileExplorer(QDialog):
    tool_missing = Signal()

    def __init__(
        self,
        source: DeviceFileSource,
        app: str = "",
        open_log: Callable[[str], None] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.source = source
        self._open_log = open_log
        self._location: DeviceLocation | None = None
        self._path_edited = False
        self._notice = ""
        self._apps_notice = ""
        self._outcome = ""
        self._pc_folder = ""
        self._saved: Path | None = None
        self._closed = False
        self._apps_job: _FileJob | None = None
        self._listing_job: _FileJob | None = None
        self._copy_job: _FileJob | None = None

        self.setWindowTitle(f"Device Files: {source.device_label}")
        self.resize(760, 520)
        self._build_place_widgets(app)
        self._build_table()
        self._build_result_widgets()
        self._build_layout()
        self._load_apps()
        self._go_to_place()
        (self.table if self._location is not None else self.app_box).setFocus()

    @property
    def is_copying(self) -> bool:
        return self._copy_job is not None

    def _build_place_widgets(self, app: str) -> None:
        self.place_box = QComboBox()
        self.place_box.setAccessibleName("Look in")
        self.place_box.addItems([place.label for place in self.source.places])
        self.place_box.setPlaceholderText("Another folder")
        self.place_box.activated.connect(self._go_to_place)

        self.app_box = QComboBox()
        self.app_box.setAccessibleName("App")
        self.app_box.setEditable(True)
        self.app_box.setInsertPolicy(QComboBox.NoInsert)
        self.app_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.app_box.setMinimumContentsLength(_APP_CHARS)
        self.app_box.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.app_box.completer().setFilterMode(Qt.MatchContains)
        self.app_box.setEditText(app)
        self.app_box.textActivated.connect(self._go_to_place)
        self.app_box.lineEdit().returnPressed.connect(self._go_to_place)

        self.path_edit = QLineEdit()
        self.path_edit.setAccessibleName("Path")
        self.path_edit.setLayoutDirection(Qt.LeftToRight)
        self.path_edit.textEdited.connect(self._on_path_edited)
        self.path_edit.returnPressed.connect(self._go_to_path)

        self.up_btn = QPushButton("Up")
        self.up_btn.clicked.connect(self.up)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)

    def _build_table(self) -> None:
        self.model = _FolderModel(self)
        self.table = QTableView()
        self.table.setAccessibleName("Files")
        self.table.setModel(self.model)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setTabKeyNavigation(False)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(_NAME_COLUMN, QHeaderView.Stretch)
        for column, sample in _COLUMN_SAMPLES.items():
            width = self.table.fontMetrics().horizontalAdvance(sample)
            self.table.setColumnWidth(column, width + 2 * SPACING_MD)
        header.setSortIndicator(_NAME_COLUMN, Qt.AscendingOrder)
        self.table.setSortingEnabled(True)
        self.table.selectionModel().selectionChanged.connect(self._update_controls)
        self.table.doubleClicked.connect(self._on_double_clicked)
        QShortcut(
            QKeySequence(Qt.Key_Backspace),
            self.table,
            activated=self.up,
            context=Qt.WidgetShortcut,
        )

        self.message = QLabel()
        self.message.setObjectName("hintLabel")
        self.message.setTextFormat(Qt.PlainText)
        self.message.setAlignment(Qt.AlignCenter)
        self.message.setWordWrap(True)
        self.message.setAttribute(Qt.WA_TransparentForMouseEvents)
        over_list = QVBoxLayout(self.table.viewport())
        over_list.setContentsMargins(SPACING_MD, SPACING_MD, SPACING_MD, SPACING_MD)
        over_list.addWidget(self.message)

    def _build_result_widgets(self) -> None:
        self.problem_list = QPlainTextEdit()
        self.problem_list.setAccessibleName("Items that were not copied")
        self.problem_list.setReadOnly(True)
        self.problem_list.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard
        )
        self.problem_list.setTabChangesFocus(True)
        option = QTextOption(Qt.AlignLeft)
        option.setTextDirection(Qt.LeftToRight)
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.problem_list.document().setDefaultTextOption(option)
        lines = _PROBLEM_LINES * self.problem_list.fontMetrics().lineSpacing()
        self.problem_list.setFixedHeight(lines + 2 * SPACING_MD)
        self.problem_list.hide()

        self.status = _WrappedLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status.setMinimumWidth(_STATUS_CHARS * self.status.fontMetrics().averageCharWidth())

        self.progress = QProgressBar()
        self.progress.setObjectName("copyProgress")
        self.progress.setAccessibleName("Copy progress")
        self.progress.setRange(0, _PROGRESS_STEPS)
        self.progress.setTextVisible(False)
        self.progress.hide()

        self.open_btn = QPushButton("Open in zLog")
        self.open_btn.clicked.connect(self._open_saved)
        self.open_btn.hide()
        self.copy_btn = QPushButton("Copy to PC…")
        self.copy_btn.setDefault(True)
        self.copy_btn.clicked.connect(self._on_copy_clicked)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.close)

    def _build_layout(self) -> None:
        self._place_label = self._label("Look in:", self.place_box)
        self._app_label = self._label("App:", self.app_box)
        self._path_label = self._label("Path:", self.path_edit)

        places = QHBoxLayout()
        places.setSpacing(SPACING_SM)
        places.addWidget(self._place_label)
        places.addWidget(self.place_box)
        places.addSpacing(SPACING_MD - SPACING_SM)
        places.addWidget(self._app_label)
        places.addWidget(self.app_box, 1)
        places.addStretch()

        path = QHBoxLayout()
        path.setSpacing(SPACING_SM)
        path.addWidget(self._path_label)
        path.addWidget(self.path_edit, 1)
        if self.source.takes_paths:
            path.addSpacing(SPACING_MD - SPACING_SM)
        else:
            self._path_label.hide()
            self.path_edit.hide()
        path.addWidget(self.up_btn)
        path.addWidget(self.refresh_btn)
        if not self.source.takes_paths:
            path.addStretch()

        bottom = QHBoxLayout()
        bottom.setSpacing(SPACING_SM)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.progress)
        bottom.addWidget(self.open_btn)
        bottom.addWidget(self.copy_btn)
        bottom.addWidget(self.close_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_MD, SPACING_MD, SPACING_MD, SPACING_MD)
        layout.setSpacing(SPACING_MD)
        layout.addLayout(places)
        layout.addLayout(path)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.problem_list)
        layout.addLayout(bottom)

        order = (
            self.place_box,
            self.app_box,
            self.path_edit,
            self.up_btn,
            self.refresh_btn,
            self.table,
            self.problem_list,
            self.open_btn,
            self.copy_btn,
            self.close_btn,
        )
        for before, after in zip(order, order[1:], strict=False):
            self.setTabOrder(before, after)

    def _label(self, text: str, buddy) -> QLabel:
        label = QLabel(text)
        label.setBuddy(buddy)
        return label

    def refresh(self) -> None:
        if self._apps_notice and self._apps_job is None:
            self._load_apps()
        if self._path_edited or self._location is not None:
            self._go_to_path()
        else:
            self._go_to_place()

    def up(self) -> None:
        above = self._location.parent if self._location is not None else None
        if above is None or self.is_copying:
            return
        self._match_place(above)
        self._open(above)

    def copy(self) -> None:
        chosen = self._chosen()
        location = self._location
        if not chosen or location is None or self.is_copying or self._listing_job is not None:
            return
        picked = QFileDialog.getExistingDirectory(self, "Copy to PC", self._pc_folder)
        if not picked or self._closed:
            return
        self._pc_folder = picked
        folder = Path(picked)
        self._saved = None
        self._show_problems(())
        self.progress.setValue(0)
        self._copy_job = self._start(
            lambda job: copy_to_pc(self.source, location, chosen, folder, job.report, job.token),
            self._on_copied,
            self._on_copy_failed,
        )
        self._update_controls()
        self._say(self.status, _LOOKING_MESSAGE)

    def cancel_copy(self) -> None:
        if self._copy_job is None or self._copy_job.cancelled:
            return
        self._copy_job.cancel()
        if self.focusWidget() is self.copy_btn:
            self.table.setFocus()
        self._update_controls()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if self.focusWidget() in (self.path_edit, self.app_box):
                return
            if self.focusWidget() is self.table:
                self._enter_selected()
                return
        super().keyPressEvent(event)

    def reject(self) -> None:
        if self._copy_job is not None and not self._copy_job.cancelled:
            self.cancel_copy()
            return
        super().reject()

    def done(self, result: int) -> None:
        self._shut_down()
        super().done(result)

    def closeEvent(self, event) -> None:
        self._shut_down()
        super().closeEvent(event)

    def _shut_down(self) -> None:
        self._closed = True
        for job in (self._apps_job, self._listing_job, self._copy_job):
            _drop(job)
        self._apps_job = self._listing_job = self._copy_job = None

    def _start(self, call: Callable[[_FileJob], object], on_success, on_failure) -> _FileJob:
        job = _FileJob(call)
        job.succeeded.connect(on_success)
        job.failed.connect(on_failure)
        job.progressed.connect(self._on_progress)
        job.start()
        return job

    def _load_apps(self) -> None:
        if not any(place.needs_app for place in self.source.places):
            return
        self.app_box.lineEdit().setPlaceholderText("Reading the phone's apps…")
        self._apps_job = self._start(
            lambda job: self.source.list_apps(job.token), self._on_apps, self._on_apps_failed
        )

    def _on_apps(self, job: _FileJob, apps: DeviceApps) -> None:
        if job is not self._apps_job:
            return
        self._apps_job = None
        editor = self.app_box.lineEdit()
        typed, cursor = editor.text(), editor.cursorPosition()
        self.app_box.blockSignals(True)
        self.app_box.clear()
        self.app_box.addItems(apps.names)
        self.app_box.setCurrentIndex(self.app_box.findText(typed, Qt.MatchExactly))
        self.app_box.setEditText(typed)
        self.app_box.blockSignals(False)
        editor.setCursorPosition(cursor)
        self._end_app_loading(apps.notice)

    def _on_apps_failed(self, job: _FileJob, message: str, tool_missing: bool) -> None:
        if job is not self._apps_job:
            return
        self._apps_job = None
        self._end_app_loading(message)
        if tool_missing:
            self.tool_missing.emit()

    def _end_app_loading(self, notice: str) -> None:
        self.app_box.lineEdit().setPlaceholderText("Package name, such as com.example.app")
        self._apps_notice = notice
        self._update_status()

    def _go_to_place(self) -> None:
        if self.is_copying or self._closed or self.place_box.currentIndex() < 0:
            return
        place = self.source.places[self.place_box.currentIndex()]
        self._show_app_box(place.needs_app)
        app = self.app_box.currentText().strip() if place.needs_app else ""
        if place.needs_app and not app:
            self._show_no_folder(self._no_app_message())
            return
        try:
            location = self.source.open_place(place, app)
        except DeviceFileError as exc:
            self._show_no_folder(str(exc))
            return
        self._open(location)

    def _go_to_path(self) -> None:
        if self.is_copying or self._closed:
            return
        if not self._path_edited and self._location is not None:
            self._open(self._location)
            return
        try:
            location = self.source.locate(self.path_edit.text())
        except DeviceFileError as exc:
            self._show_no_folder(str(exc), keep_path=True)
            return
        self._match_place(location)
        self._open(location)

    def _match_place(self, location: DeviceLocation) -> None:
        app = location.app or self.app_box.currentText().strip()
        best, best_path = -1, ""
        for index, place in enumerate(self.source.places):
            if place.needs_app and not app:
                continue
            try:
                root = self.source.open_place(place, app)
            except DeviceFileError:
                continue
            if _is_within(location, root) and (best < 0 or len(root.path) > len(best_path)):
                best, best_path = index, root.path
        self.place_box.setCurrentIndex(best)
        if location.app:
            self.app_box.setEditText(location.app)
        self._show_app_box(best >= 0 and self.source.places[best].needs_app)

    def _show_app_box(self, needed: bool) -> None:
        self._app_label.setVisible(needed)
        self.app_box.setVisible(needed)

    def _no_app_message(self) -> str:
        other = next((place.label for place in self.source.places if not place.needs_app), "")
        return "Choose an app to see its files" + (f", or look in {other}." if other else ".")

    def _show_no_folder(self, message: str, keep_path: bool = False) -> None:
        self._stop_listing()
        self._location = None
        if not keep_path:
            self._set_path("")
        self._say(self.message, message)
        self._update_controls()

    def _open(self, location: DeviceLocation) -> None:
        shown = printable(self.source.display_path(location))
        self._set_path(shown)
        if self._listing_job is not None and location == self._location:
            return
        self._stop_listing()
        self._location = location
        self._say(self.message, f"Reading {shown}…")
        self._listing_job = self._start(
            lambda job: _SortedFolder.of(self.source.list_folder(location, job.token)),
            self._on_listed,
            self._on_list_failed,
        )
        self._update_controls()

    def _stop_listing(self) -> None:
        _drop(self._listing_job)
        self._listing_job = None
        self._notice = ""
        self.model.show_folder(_SortedFolder())
        self._update_status()

    def _on_listed(self, job: _FileJob, folder: _SortedFolder) -> None:
        if job is not self._listing_job:
            return
        self._listing_job = None
        self.model.show_folder(folder)
        self.table.scrollToTop()
        self.table.selectionModel().setCurrentIndex(
            self.model.index(0, 0), QItemSelectionModel.NoUpdate
        )
        if folder.entries:
            self._notice = folder.notice
            self._say(self.message, "")
        else:
            self._say(self.message, folder.notice or _EMPTY_MESSAGE)
        self._update_status()
        self._update_controls()

    def _on_list_failed(self, job: _FileJob, message: str, tool_missing: bool) -> None:
        if job is not self._listing_job:
            return
        self._listing_job = None
        self._say(self.message, message)
        self._update_controls()
        if tool_missing:
            self.tool_missing.emit()

    def _set_path(self, text: str) -> None:
        self._path_edited = False
        if text != self.path_edit.text():
            self.path_edit.setText(text)

    def _on_path_edited(self) -> None:
        self._path_edited = True

    def _on_double_clicked(self, index: QModelIndex) -> None:
        self._open_entry(self.model.entry(index.row()))

    def _open_entry(self, entry: DeviceFile) -> None:
        if entry.kind in _OPENABLE and self._location is not None and not self.is_copying:
            self._open(self._location.child(entry.name))

    def _enter_selected(self) -> None:
        if self.is_copying:
            return
        chosen = self._chosen()
        current = self.table.currentIndex()
        if not chosen and current.isValid():
            chosen = (self.model.entry(current.row()),)
        if len(chosen) == 1 and chosen[0].kind in _OPENABLE:
            self._open_entry(chosen[0])
        else:
            self.copy()

    def _chosen(self) -> tuple[DeviceFile, ...]:
        rows = sorted(index.row() for index in self.table.selectionModel().selectedRows())
        return tuple(self.model.entry(row) for row in rows)

    def _on_copy_clicked(self) -> None:
        if self.is_copying:
            self.cancel_copy()
        else:
            self.copy()

    def _on_progress(self, job: _FileJob, progress: CopyProgress) -> None:
        if job is not self._copy_job:
            return
        self.status.setText(_progress_text(progress))
        self.progress.setValue(_progress_step(progress))

    def _on_copied(self, job: _FileJob, result: CopyResult) -> None:
        if job is not self._copy_job:
            return
        self._saved = result.saved[0] if len(result.saved) == 1 else None
        self._show_problems(result.problems)
        self._end_copy(_result_text(result, self._pc_folder))

    def _on_copy_failed(self, job: _FileJob, message: str, tool_missing: bool) -> None:
        if job is not self._copy_job:
            return
        known = "No files were copied." if tool_missing else _KEPT_MESSAGE
        self._end_copy(f"{message} {known}")
        if tool_missing:
            self.tool_missing.emit()

    def _end_copy(self, outcome: str) -> None:
        self._copy_job = None
        self._outcome = outcome
        self._update_controls()
        self._update_status()

    def _open_saved(self) -> None:
        if self._open_log is not None and self._saved is not None:
            self._open_log(str(self._saved))

    def _show_problems(self, problems: Sequence[str]) -> None:
        lines = list(problems[:_MAX_PROBLEMS])
        if len(problems) > _MAX_PROBLEMS:
            lines.append(f"… and {len(problems) - _MAX_PROBLEMS:,} more.")
        self.problem_list.setPlainText("\n".join(lines))
        self.problem_list.setVisible(bool(lines))

    def _update_controls(self) -> None:
        copying = self.is_copying
        for widget in (self.place_box, self.app_box, self.path_edit, self.refresh_btn):
            widget.setEnabled(not copying)
        above = self._location.parent if self._location is not None else None
        self.up_btn.setEnabled(not copying and above is not None)
        self.progress.setVisible(copying)
        self.open_btn.setVisible(
            not copying and self._saved is not None and self._open_log is not None
        )
        if not copying:
            self.copy_btn.setText("Copy to PC…")
            self.copy_btn.setEnabled(
                self._listing_job is None and self.table.selectionModel().hasSelection()
            )
            return
        self.copy_btn.setText("Cancelling…" if self._copy_job.cancelled else "Cancel")
        self.copy_btn.setEnabled(not self._copy_job.cancelled)

    def _update_status(self) -> None:
        if self.is_copying:
            return
        parts = (self._notice, self._apps_notice, self._outcome)
        self._say(self.status, "\n".join(part for part in parts if part))

    def _say(self, label: QLabel, message: str) -> None:
        if label is self.message:
            label.setVisible(bool(message))
        shown = _LONG_RUN.sub("\\g<0>\u200b", message)
        if shown == label.text():
            return
        label.setText(shown)
        if message:
            QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(label, message))


def _drop(job: _FileJob | None) -> None:
    if job is None:
        return
    job.succeeded.disconnect()
    job.failed.disconnect()
    job.progressed.disconnect()
    job.cancel()


def _is_within(location: DeviceLocation, root: DeviceLocation) -> bool:
    if location.app != root.app:
        return False
    inside = f"{root.path.rstrip('/')}/" if root.path else ""
    return location.path == root.path or location.path.startswith(inside)


def _cell_text(entry: DeviceFile, column: int) -> str:
    if column == _NAME_COLUMN:
        return printable(entry.name)
    if column == _TYPE_COLUMN:
        return _KIND_LABELS[entry.kind]
    if column == _SIZE_COLUMN:
        return _size_text(entry.size) if entry.kind == "file" else ""
    return _time_text(entry.modified)


def _size_text(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    amount = float(size)
    for unit in ("KB", "MB", "GB", "TB"):
        amount /= 1024
        if amount < 1000 or unit == "TB":
            break
    return f"{amount:.1f} {unit}"


def _time_text(seconds: int) -> str:
    if not seconds:
        return ""
    try:
        return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")
    except OSError, OverflowError, ValueError:
        return ""


def _count(number: int, noun: str) -> str:
    return f"{number:,} {noun}" if number == 1 else f"{number:,} {noun}s"


def _progress_text(progress: CopyProgress) -> str:
    if progress.counting:
        return f"{_LOOKING_MESSAGE} {_count(progress.files_found, 'file')} found"
    return (
        f"Copying: {progress.files_done:,} of {_count(progress.files_found, 'file')}, "
        f"{_size_text(progress.bytes_done)} of {_size_text(progress.bytes_total)}"
    )


def _progress_step(progress: CopyProgress) -> int:
    if progress.counting:
        return 0
    done, total = progress.bytes_done, progress.bytes_total
    if not total:
        done, total = progress.files_done, progress.files_found
    return min(_PROGRESS_STEPS, _PROGRESS_STEPS * done // total) if total else 0


def _result_text(result: CopyResult, folder: str) -> str:
    saved = len(result.saved)
    problems = len(result.problems)
    if result.cancelled or result.stopped:
        verb = "was" if result.files == 1 else "were"
        copied = f"{saved:,} of {_count(result.files, 'file')} {verb} copied."
        parts = [result.stopped or "Cancelled.", copied if saved else "No files were copied."]
    elif problems:
        parts = [f"Copied {_count(saved, 'file')}."]
    else:
        parts = [f"Copied {_count(saved, 'file')} to {Path(folder).name or folder}."]
    if problems:
        verb = "was" if problems == 1 else "were"
        parts.append(f"{_count(problems, 'item')} {verb} not copied; see the list.")
    if result.renamed:
        verb = "was" if result.renamed == 1 else "were"
        parts.append(f"{_count(result.renamed, 'item')} {verb} saved under another name.")
    return " ".join(parts)
