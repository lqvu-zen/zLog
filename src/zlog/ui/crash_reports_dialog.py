from __future__ import annotations

import html
import os
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent, QFont, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from zlog.core.applog import get_logger
from zlog.core.crash_reports import (
    CrashReport,
    CrashReportError,
    CrashReportList,
    CrashReportSource,
    ReportSymbols,
    filter_reports,
    report_file_name,
    symbolicate_report,
)
from zlog.core.redact import redact_text
from zlog.ui.theme import SPACING_MD, SPACING_SM

_log = get_logger()

_COLUMNS = ("Time", "App", "Type", "Reason")
_COLUMN_SAMPLES = ("0000-00-00 00:00:00", "com.example.application", "Not responding")
_REASON_COLUMN = 3
_STOP_WAIT_MS = 3000

_live_jobs: set[_SourceJob] = set()


class _SourceJob(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, source: CrashReportSource, call: Callable[[], object]):
        super().__init__()
        self._source = source
        self._call = call
        self.cancelled = False
        self.finished.connect(self._retire)
        _live_jobs.add(self)

    def run(self) -> None:
        try:
            result = self._call()
        except CrashReportError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            _log.exception("Crash report source failed")
            self.failed.emit(f"The crash reports could not be read: {exc}")
        else:
            self.succeeded.emit(result)

    def cancel(self) -> None:
        self.cancelled = True
        self._source.cancel()

    def _retire(self) -> None:
        self.wait()
        QTimer.singleShot(0, partial(_live_jobs.discard, self))


def stop_jobs() -> None:
    for job in [job for job in _live_jobs if job.cancelled]:
        job.wait(_STOP_WAIT_MS)


class CrashReportsDialog(QDialog):
    def __init__(
        self,
        source: CrashReportSource,
        symbols: ReportSymbols,
        redact: Callable[[], bool],
        resolve_native: Callable[[str, str], None],
        font: QFont,
        app_filter: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.source = source
        self._symbols = symbols
        self._redact = redact
        self._resolve_native = resolve_native
        self._reports: list[CrashReport] = []
        self._notice = ""
        self._error = ""
        self._outcome = ""
        self._closed = False
        self._job: _SourceJob | None = None
        self._reading: CrashReport | None = None
        self._shown: CrashReport | None = None
        self._raw: str | None = None
        self._display = ""

        self.setWindowTitle(f"Crash Reports: {source.device_label}")
        self.resize(760, 520)
        self._build_widgets(font, app_filter)
        self._build_layout()
        self.refresh()

    def _build_widgets(self, font: QFont, app_filter: str) -> None:
        self.filter_edit = QLineEdit(app_filter)
        self.filter_edit.setAccessibleName("Filter by app")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self._on_filter_changed)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)

        self.table = QTableWidget(0, len(_COLUMNS), self)
        self.table.setAccessibleName("Crash reports")
        self.table.setHorizontalHeaderLabels(list(_COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setTabKeyNavigation(False)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(_REASON_COLUMN, QHeaderView.Stretch)
        for column, sample in enumerate(_COLUMN_SAMPLES):
            width = self.table.fontMetrics().horizontalAdvance(sample)
            self.table.setColumnWidth(column, width + 2 * SPACING_MD)
        self.table.itemSelectionChanged.connect(self._show_selected)

        self.text = QPlainTextEdit()
        self.text.setAccessibleName("Report text")
        self.text.setReadOnly(True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.text.setTabChangesFocus(True)
        self.text.setFont(font)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        option = self.text.document().defaultTextOption()
        option.setTextDirection(Qt.LeftToRight)
        option.setAlignment(Qt.AlignLeft)
        option.setWrapMode(QTextOption.NoWrap)
        self.text.document().setDefaultTextOption(option)

        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)

        self.save_btn = QPushButton("Save…")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self.save)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.close)

    def _build_layout(self) -> None:
        label = QLabel("Filter by app:")
        label.setBuddy(self.filter_edit)
        top = QHBoxLayout()
        top.setSpacing(SPACING_SM)
        top.addWidget(label)
        top.addWidget(self.filter_edit, 1)
        top.addSpacing(SPACING_MD)
        top.addWidget(self.refresh_btn)

        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(self.text)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([self.height() // 3, 2 * self.height() // 3])

        bottom = QHBoxLayout()
        bottom.setSpacing(SPACING_SM)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.save_btn)
        bottom.addWidget(self.close_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_MD, SPACING_MD, SPACING_MD, SPACING_MD)
        layout.setSpacing(SPACING_MD)
        layout.addLayout(top)
        layout.addWidget(self.splitter, 1)
        layout.addLayout(bottom)

        order = (
            self.filter_edit,
            self.refresh_btn,
            self.table,
            self.text,
            self.save_btn,
            self.close_btn,
        )
        for before, after in zip(order, order[1:], strict=False):
            self.setTabOrder(before, after)
        self.table.setFocus()

    def refresh(self) -> None:
        if self._job is not None or self._closed:
            return
        self._outcome = ""
        self._start(self.source.list_reports, self._on_listed, self._on_list_failed)

    def refresh_text(self) -> None:
        if self._raw is None or self._shown is None:
            return
        self._resolve_native(self._raw, self._shown.abi)
        display = symbolicate_report(self._raw, self._symbols.for_abi(self._shown.abi))
        if display == self._display:
            return
        vertical = self.text.verticalScrollBar().value()
        horizontal = self.text.horizontalScrollBar().value()
        self._set_display(display)
        self.text.verticalScrollBar().setValue(vertical)
        self.text.horizontalScrollBar().setValue(horizontal)

    def save(self) -> None:
        if self._shown is None or self._raw is None:
            return
        content = redact_text(self._display) if self._redact() else self._display
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save crash report",
            report_file_name(self._shown),
            "Text files (*.txt);;All files (*)",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", errors="replace") as fh:
                fh.write(content)
        except OSError as exc:
            self._outcome = f"Could not save: {exc.strerror or exc}."
        else:
            self._outcome = f"Saved to {os.path.basename(path)}."
        self._update_status()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.filter_edit.hasFocus():
            self.table.setFocus()
            return
        super().keyPressEvent(event)

    def done(self, result: int) -> None:
        self._shut_down()
        super().done(result)

    def closeEvent(self, event) -> None:
        self._shut_down()
        super().closeEvent(event)

    def _shut_down(self) -> None:
        self._closed = True
        job, self._job = self._job, None
        if job is not None:
            job.succeeded.disconnect()
            job.failed.disconnect()
            job.cancel()

    def _start(self, call: Callable[[], object], on_success, on_failure) -> None:
        job = _SourceJob(self.source, call)
        job.succeeded.connect(on_success)
        job.failed.connect(on_failure)
        self._job = job
        self._update_status()
        job.start()

    def _on_listed(self, result: CrashReportList) -> None:
        if self._closed:
            return
        self._job = None
        self._error = ""
        self._reports = list(result.reports)
        self._notice = result.notice
        self._fill_table()

    def _on_list_failed(self, message: str) -> None:
        if self._closed:
            return
        self._job = None
        self._error = message
        if self._reports:
            self._error += " The list above is from the earlier read."
        self._show_selected()

    def _on_read(self, text: str) -> None:
        if self._closed:
            return
        report, self._reading, self._job = self._reading, None, None
        if report is not None and report == self._selected():
            self._show_text(report, text)
        self._show_selected()

    def _on_read_failed(self, message: str) -> None:
        if self._closed:
            return
        report, self._reading, self._job = self._reading, None, None
        if report is not None and report == self._selected():
            self._outcome = message
            self.text.setPlaceholderText("")
            self._update_status()
            return
        self._show_selected()

    def _fill_table(self) -> None:
        selected = self._selected()
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self._reports))
        for row, report in enumerate(self._reports):
            for column, value in enumerate((report.time, report.app, report.kind, report.reason)):
                item = QTableWidgetItem(value)
                item.setToolTip(f"<qt>{html.escape(value)}</qt>" if value else "")
                item.setData(Qt.UserRole, report)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        self._apply_filter(selected)

    def _on_filter_changed(self) -> None:
        self._outcome = ""
        self._apply_filter(self._selected())

    def _apply_filter(self, preferred: CrashReport | None) -> None:
        kept = {report.id for report in filter_reports(self._reports, self.filter_edit.text())}
        visible = []
        for row, report in enumerate(self._reports):
            hidden = report.id not in kept
            self.table.setRowHidden(row, hidden)
            if not hidden:
                visible.append(row)
        wanted = preferred.id if preferred is not None else None
        target = next((row for row in visible if self._reports[row].id == wanted), None)
        if target is None:
            target = visible[0] if visible else -1
        self.table.blockSignals(True)
        self.table.setCurrentCell(target, 0)
        self.table.blockSignals(False)
        self._show_selected()

    def _visible_count(self) -> int:
        return sum(not self.table.isRowHidden(row) for row in range(self.table.rowCount()))

    def _selected(self) -> CrashReport | None:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].data(Qt.UserRole) if rows else None

    def _show_selected(self) -> None:
        report = self._selected()
        if report is None:
            self._clear_text("")
        elif report.text is not None:
            self._show_text(report, report.text)
        elif self._shown is None or self._shown.id != report.id:
            self._clear_text("Reading report…")
            if self._job is None:
                self._reading = report
                self._start(
                    partial(self.source.read_report, report), self._on_read, self._on_read_failed
                )
        self._update_status()

    def _clear_text(self, placeholder: str) -> None:
        self._outcome = ""
        self._shown = None
        self._raw = None
        self._set_display("")
        self.text.setPlaceholderText(placeholder)

    def _show_text(self, report: CrashReport, text: str) -> None:
        same_report = self._shown is not None and self._shown.id == report.id
        self._shown = report
        self._raw = text
        if same_report:
            self.refresh_text()
            return
        self._outcome = ""
        self.text.setPlaceholderText("")
        self._resolve_native(text, report.abi)
        self._set_display(symbolicate_report(text, self._symbols.for_abi(report.abi)))

    def _set_display(self, display: str) -> None:
        self._display = display
        self.text.setPlainText(display)

    def _update_status(self) -> None:
        busy = self._job is not None
        self.refresh_btn.setEnabled(not busy)
        self.save_btn.setEnabled(not busy and self._raw is not None)
        message = self._status_text()
        if message == self.status.text():
            return
        self.status.setText(message)
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self.status, message))

    def _status_text(self) -> str:
        if self._job is not None and self._reading is None:
            return f"Reading crash reports from {self.source.device_label}…"
        if self._outcome:
            return self._outcome
        if self._error:
            return self._error
        total = len(self._reports)
        if not total:
            return self._notice or self.source.empty_message
        shown = self._visible_count()
        if not shown:
            needle = self.filter_edit.text().strip()
            return f"No reports match “{needle}”. Clear the filter to see all {total}."
        noun = "report" if total == 1 else "reports"
        return f"{shown} of {total} {noun} shown. {self._notice}".strip()
