"""Widget creation and layout for :class:`~zlog.ui.main_window.MainWindow`.

Extracted verbatim from the window so `main_window.py` stays a coordinator rather
than a 3,600-line file (see docs/plans/main-window-split.md). These are plain
functions taking the window and assigning onto it — `win.table`, `win.query`, … —
so every existing `window.<widget>` reference keeps working unchanged.

Call order matters and is owned by `MainWindow.__init__`: widgets, then layout.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTabBar,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from zlog.ui.detail_pane import DetailPane
from zlog.ui.empty_state import CAPTURE_PC, GET_ADB, OPEN_LOG, EmptyState
from zlog.ui.filter_chips import FilterChipBar
from zlog.ui.header_controls import IconButton, MatchNav, StreamButton, SymbolsButton
from zlog.ui.heat_scrollbar import HeatScrollBar
from zlog.ui.histogram_bar import HistogramBar
from zlog.ui.level_summary_widget import LevelSummaryWidget
from zlog.ui.log_delegate import LogItemDelegate
from zlog.ui.log_header_bar import LogHeaderBar
from zlog.ui.log_model import COLUMNS
from zlog.ui.presets_dock import PresetsDock
from zlog.ui.query_line_edit import QueryLineEdit
from zlog.ui.symbols_popup import SymbolsPopup
from zlog.ui.table_view import LogTableView
from zlog.ui.theme import SPACING_MD, THEMES

# Min-level selector contents. They live here (not in main_window) because the
# level combo is built here and nothing else referenced them.
LEVELS = ["V", "D", "I", "W", "E", "F"]
LEVEL_NAMES = {"V": "Verbose", "D": "Debug", "I": "Info", "W": "Warn", "E": "Error", "F": "Fatal"}


def build_widgets(win) -> None:
    """Create the model/proxy/view and every toolbar widget (no layout yet)."""
    win._sessions = [win._make_session()]
    win._active_index = 0
    win.tab_bar = QTabBar()
    win.tab_bar.setTabsClosable(True)
    win.tab_bar.setMovable(True)  # drag to reorder; _on_tab_moved keeps sessions in sync
    win.tab_bar.setExpanding(False)
    win.tab_bar.setDocumentMode(True)
    win.tab_bar.addTab("Device")
    win._update_tab_closability()
    win.new_tab_btn = QPushButton("+")
    win.new_tab_btn.setObjectName("newTabButton")
    win.new_tab_btn.setToolTip("New tab (Ctrl+T)")
    win.new_tab_btn.setFixedWidth(28)
    win.new_tab_btn.setFocusPolicy(Qt.NoFocus)
    win.new_tab_btn.clicked.connect(win._new_tab)

    win.table = LogTableView()
    win.table.setModel(win.proxy)
    win.heat_bar = HeatScrollBar()  # scrollbar with error-position ticks
    win.table.setVerticalScrollBar(win.heat_bar)
    win.table.setSelectionBehavior(QTableView.SelectRows)
    win.table.verticalHeader().setVisible(False)
    win.table.horizontalHeader().setVisible(False)
    win.table.setShowGrid(False)
    win.table.setAlternatingRowColors(False)
    # Android-Studio-style dense view: one line per entry. Show only column 0
    # stretched full-width and paint the whole entry with a delegate (the model
    # stays virtualized — the delegate runs only for visible rows).
    win.table.setFont(win._make_log_font())
    win.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    for col in range(1, len(COLUMNS)):
        win.table.setColumnHidden(col, True)
    win.log_delegate = LogItemDelegate(win)
    win.table.setItemDelegateForColumn(0, win.log_delegate)
    win.log_delegate.view = win.table
    # Labels the delegate's freehand segments (Time/PID·TID/Tag/Lvl/Message) —
    # `model` is a bound property (not a fixed reference) so the header follows
    # whichever tab is active without extra rewiring on tab switch.
    win.log_header = LogHeaderBar(win.log_delegate, lambda: win.model)
    win.log_header.setFont(win.table.font())
    # Copy (Ctrl+C) and Select All: keyboard shortcuts via addAction, plus a
    # custom right-click menu that also offers per-tag highlighting.
    win.copy_action = QAction("Copy", win)
    win.copy_action.setShortcut(QKeySequence.Copy)
    # Only handle Ctrl+C when the table (or a child) has focus, so a selection
    # in the detail pane copies its own text instead of the whole log line.
    win.copy_action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
    win.copy_action.triggered.connect(win.copy_selection)
    win.select_all_action = QAction("Select All", win)
    win.select_all_action.triggered.connect(win.table.selectAll)
    win.bookmark_action = QAction("Toggle Bookmark", win)
    win.bookmark_action.setShortcut("Ctrl+B")
    win.bookmark_action.triggered.connect(win._toggle_bookmark)
    win.isolate_action = QAction("Isolate", win)
    win.isolate_action.setShortcut("Ctrl+I")
    win.isolate_action.triggered.connect(lambda: win._toggle_isolate(win._current_entry()))
    win.table.addAction(win.copy_action)
    win.table.addAction(win.select_all_action)
    win.table.addAction(win.bookmark_action)
    win.table.addAction(win.isolate_action)
    win.table.setContextMenuPolicy(Qt.CustomContextMenu)
    win.table.customContextMenuRequested.connect(win._show_table_menu)
    win.table.fold_toggle_requested.connect(win._on_fold_toggle_requested)

    # Detail pane: full, wrapped text of the selected row (read-only).
    win.detail = QPlainTextEdit()
    win.detail.setReadOnly(True)
    win.detail.setPlaceholderText("Select a line to see its full message here.")
    win.detail.setMaximumBlockCount(0)

    # Row 1: device + stream controls.
    win.device_box = QComboBox()
    win.device_box.setMinimumWidth(130)
    win.refresh_btn = IconButton("refresh", "Refresh devices", "Refresh devices")
    win.connect_btn = QPushButton("Wi-Fi…")
    win.connect_btn.setToolTip(
        "Add a device over Wi-Fi (adb connect host:port) — not the log stream control"
    )
    win.stream_btn = StreamButton()
    win.pause_btn = QPushButton("Pause")
    win.pause_btn.setToolTip("Pause the view (keep capturing; new lines buffer until Resume)")
    win.pause_btn.setEnabled(False)
    win.clear_btn = IconButton("clear", "Clear the log view", "Clear the log view")
    win.clear_device_btn = QPushButton("Clear device")
    win.clear_device_btn.setToolTip("Wipe the device's logcat buffer (adb logcat -c)")
    win.follow_btn = QToolButton()
    win.follow_btn.setText("Follow")
    win.follow_btn.setCheckable(True)
    win.follow_btn.setChecked(True)
    win.follow_btn.setFocusPolicy(Qt.TabFocus)
    win.follow_btn.setToolTip("Keep the newest line in view")
    win.to_top_btn = IconButton("to-top", "Scroll to the oldest line", "Scroll to the oldest line")
    win.to_latest_btn = IconButton(
        "to-latest", "Scroll to the newest line", "Scroll to the newest line"
    )

    # Row 2: filters.
    win.package_box = QComboBox()
    win.package_box.setEditable(True)
    win.package_box.setMinimumWidth(160)
    win.package_box.lineEdit().setPlaceholderText("App, e.g. com.example.app or myapp.exe")
    win.package_box.lineEdit().setClearButtonEnabled(True)
    win.load_pkgs_btn = IconButton(
        "refresh",
        "List apps seen in the log and (on Windows) currently running",
        "Load running apps",
    )
    win.launch_app_btn = QPushButton("Launch App…")
    win.launch_app_btn.setToolTip(
        "Start a program and capture its console output (and its Windows "
        "debug output) from the first line"
    )
    win.launch_app_btn.clicked.connect(win.launch_app)

    win.level_box = QComboBox()
    for letter in LEVELS:
        win.level_box.addItem(LEVEL_NAMES[letter], letter)  # text = name, data = letter
    win.level_box.setToolTip("Minimum log level (V \u2264 D \u2264 I \u2264 W \u2264 E \u2264 F)")

    win.search = QLineEdit()
    win.search.setPlaceholderText("Filter by tag or message…")
    win.exclude = QLineEdit()
    win.exclude.setPlaceholderText("Exclude…")
    win.exclude.setToolTip("Hide lines matching this term (uses the Regex/Case toggles)")
    win.exclude.setMinimumWidth(150)
    win.match_nav = MatchNav()
    win.match_label = win.match_nav.label
    win.regex_check = QCheckBox("Regex")
    win.case_check = QCheckBox("Case")
    win.case_check.setToolTip("Match the search case-sensitively")
    win.search_mode_box = QComboBox()
    win.search_mode_box.addItem("Filter", "filter")
    win.search_mode_box.addItem("Highlight", "highlight")
    win.search_mode_box.setToolTip("Filter hides non-matches; Highlight tints matches")
    # Context-aware: "Save filter…" for an unsaved filter, "Update ‹name›" once a
    # saved filter is applied (see _refresh_save_update_button).
    win.save_update_btn = QPushButton("Save filter…")
    win.clear_filters_btn = QPushButton("Clear filters")
    win.clear_filters_btn.setToolTip("Reset all filters (level, search, tag, app, time…)")

    win.count_label = LevelSummaryWidget(LEVEL_NAMES)
    win.adb_status = QPushButton("adb not found · Get adb…")
    win.adb_status.setObjectName("linkButton")
    win.adb_status.setAccessibleName("adb not found, get adb")
    win.adb_status.setAutoDefault(False)
    win.adb_status.hide()
    win.presets_dock = PresetsDock(win)
    win.presets_list = win.presets_dock.presets_list
    win.preset_preview = win.presets_dock.preset_preview
    win.spark_label = QLabel("")
    win.spark_label.setToolTip("Error rate over the last 500 lines")
    win.incident_label = QLabel("")
    win.incident_label.setToolTip(
        "Detected crashes/ANRs — View → Next/Previous Incident to jump to one"
    )

    win.symbols_popup = SymbolsPopup(win)
    win.mapping_path_edit = win.symbols_popup.mapping_path_edit
    win.load_mapping_btn = win.symbols_popup.load_mapping_btn
    win.clear_mapping_btn = win.symbols_popup.clear_mapping_btn
    win.symbols_dir_edit = win.symbols_popup.symbols_dir_edit
    win.load_symbols_btn = win.symbols_popup.load_symbols_btn
    win.clear_symbols_btn = win.symbols_popup.clear_symbols_btn
    win.symbolicate_check = win.symbols_popup.symbolicate_check
    win.symbols_btn = SymbolsButton()
    win.symbols_btn.setFocusPolicy(Qt.TabFocus)
    win.symbols_btn.clicked.connect(lambda: win.symbols_popup.open_below(win.symbols_btn))
    win.symbols_popup.loaded_changed.connect(
        lambda _loaded: win.symbols_btn.set_loaded(win.symbols_popup.loaded_summary())
    )

    # Single query bar, parsed into the filters.
    win.query = QueryLineEdit()
    win.query.setPlaceholderText("Filter — e.g. level:E tag:Activity package:com.x -noise text")
    win.query.setClearButtonEnabled(True)
    # Context-aware autocomplete (keys / level names / live tag+pid+proc values).
    # Replaces the old whole-line history completer; the query bar owns its own.
    win.query.set_context_provider(win._completion_context)
    win.query.set_trailing_widget(win.match_nav)

    win.themed_controls = [
        win.refresh_btn,
        win.stream_btn,
        win.clear_btn,
        win.to_top_btn,
        win.to_latest_btn,
        win.load_pkgs_btn,
        win.symbols_btn,
        win.match_nav,
    ]
    for control in win.themed_controls:
        control.set_theme(THEMES["Light"])


def build_layout(win) -> None:
    """Arrange the widgets built in _build_widgets into the window."""
    win._splitter = QSplitter(Qt.Vertical)
    table_pane = QWidget()
    table_pane_layout = QVBoxLayout(table_pane)
    table_pane_layout.setContentsMargins(0, 0, 0, 0)
    table_pane_layout.setSpacing(0)
    table_pane_layout.addWidget(win.log_header)
    table_pane_layout.addWidget(win.table)
    win._splitter.addWidget(table_pane)
    win.detail_pane = DetailPane(win._splitter, win.detail)
    win._splitter.setStretchFactor(0, 1)
    win._splitter.setStretchFactor(1, 0)

    # Control bar: device/stream controls and package controls on one row,
    # split by a vertical divider (there's room, and it saves a stacked row).
    top_row = QHBoxLayout()
    groups = (
        (QLabel("Device:"), win.device_box, win.refresh_btn, win.connect_btn),
        (
            win.stream_btn,
            win.pause_btn,
            win.launch_app_btn,
            win.clear_btn,
            win.clear_device_btn,
        ),
        (win.follow_btn, win.to_top_btn, win.to_latest_btn),
        (QLabel("App:"), win.package_box, win.load_pkgs_btn),
        (QLabel("Level:"), win.level_box),
        (win.symbols_btn,),
    )
    for index, group in enumerate(groups):
        if index:
            top_row.addSpacing(SPACING_MD)
            top_row.addWidget(_vsep())
            top_row.addSpacing(SPACING_MD)
        for widget in group:
            top_row.addWidget(widget)
    top_row.addStretch(1)

    # Filter bar: the query box on its own full-width row, plus match
    # navigation (F3/Shift+F3) feedback for the free-text portion of it.
    filter_row = QHBoxLayout()
    filter_row.addWidget(win.query)
    filter_row.addWidget(win.save_update_btn)
    filter_row.addWidget(win.clear_filters_btn)

    header_bar = QWidget()
    header_bar.setObjectName("headerBar")
    header_layout = QVBoxLayout(header_bar)
    header_layout.setContentsMargins(0, 0, 0, 0)
    header_layout.addLayout(top_row)
    header_layout.addLayout(filter_row)

    win.chip_bar = FilterChipBar()
    win.chip_bar.remove_requested.connect(win._remove_query_span)

    win.histogram_bar = HistogramBar()
    win.histogram_bar.seek_requested.connect(win._seek_to_source_row)
    win.histogram_bar.hide()  # opt-in, toggled from View

    tab_row = QHBoxLayout()
    tab_row.setContentsMargins(0, 0, 0, 0)
    tab_row.setSpacing(2)
    tab_row.addWidget(win.tab_bar)
    tab_row.addWidget(win.new_tab_btn)
    tab_row.addStretch(1)

    layout = QVBoxLayout()
    layout.addLayout(tab_row)
    layout.addWidget(header_bar)
    layout.addWidget(win.chip_bar)
    layout.addWidget(win.histogram_bar)
    layout.addWidget(win._splitter)
    container = QWidget()
    container.setLayout(layout)
    win.setCentralWidget(container)
    _set_header_tab_order(win)

    # Manage presets from the list's right-click menu (Add/Edit/Rename/Delete);
    # double-click applies. Save/Update the current filter uses the filter-row button.
    win.addDockWidget(Qt.LeftDockWidgetArea, win.presets_dock)

    # Bookmarks dock (right side): navigable, labelable landmarks. Hidden by
    # default so the window isn't busier out of the box (open from View).
    bpanel = QWidget()
    blayout = QVBoxLayout(bpanel)
    blayout.setContentsMargins(6, 6, 6, 6)
    blayout.addWidget(QLabel("Bookmarks"))
    win.bookmarks_list = QListWidget()
    win.bookmarks_list.setToolTip("Double-click to jump; use the buttons to label or remove")
    win.bookmarks_list.itemActivated.connect(win._jump_to_bookmark_item)
    blayout.addWidget(win.bookmarks_list)
    brow = QHBoxLayout()
    win.edit_note_btn = QPushButton("Edit note…")
    win.edit_note_btn.clicked.connect(win._edit_bookmark_note)
    win.remove_bookmark_btn = QPushButton("Remove")
    win.remove_bookmark_btn.clicked.connect(win._remove_selected_bookmark)
    brow.addWidget(win.edit_note_btn)
    brow.addWidget(win.remove_bookmark_btn)
    blayout.addLayout(brow)
    win.bookmarks_dock = QDockWidget("Bookmarks", win)
    win.bookmarks_dock.setObjectName("bookmarksDock")
    win.bookmarks_dock.setWidget(bpanel)
    win.addDockWidget(Qt.RightDockWidgetArea, win.bookmarks_dock)
    win.bookmarks_dock.hide()
    win.model.bookmarksChanged.connect(win._rebuild_bookmarks_list)
    win.setStatusBar(QStatusBar())
    win.statusBar().addPermanentWidget(win.adb_status)
    win.statusBar().addPermanentWidget(win.incident_label)
    win.statusBar().addPermanentWidget(win.spark_label)
    win.statusBar().addPermanentWidget(win.count_label)
    _build_empty_state(win)


def _set_header_tab_order(win) -> None:
    order = (
        win.device_box,
        win.refresh_btn,
        win.connect_btn,
        win.stream_btn,
        win.pause_btn,
        win.launch_app_btn,
        win.clear_btn,
        win.clear_device_btn,
        win.follow_btn,
        win.to_top_btn,
        win.to_latest_btn,
        win.package_box,
        win.load_pkgs_btn,
        win.level_box,
        win.symbols_btn,
        win.query,
        win.match_nav.previous_btn,
        win.match_nav.next_btn,
        win.save_update_btn,
        win.clear_filters_btn,
    )
    for first, second in zip(order, order[1:], strict=False):
        QWidget.setTabOrder(first, second)


def _build_empty_state(win) -> None:
    win.empty_state = EmptyState(
        win.table.viewport(), win._get_adb, win.capture_debug_output, win.open_log
    )
    previous = win.table
    for action in (GET_ADB, CAPTURE_PC, OPEN_LOG):
        button = win.empty_state.buttons[action]
        QWidget.setTabOrder(previous, button)
        previous = button


def _vsep() -> QFrame:
    """A thin vertical separator that visually groups related toolbar controls."""
    line = QFrame()
    line.setFrameShape(QFrame.VLine)
    line.setFrameShadow(QFrame.Sunken)
    return line
