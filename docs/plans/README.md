# Plans

zLog uses **plan-first** development: before writing code for any feature, fix, or
notable change, write a plan here and get it approved. Plans are living documents —
update the status as work proceeds, and mark it Done when shipped.

## Why

A short plan front-loads the thinking that keeps zLog's invariants intact (Qt-free
`core`, one-way `ui → adb → core` deps, workers reaching the UI only via signals,
a virtualized model). It also gives a place to agree on scope before code exists,
which is cheaper than reworking a built feature.

## How to use

- **One plan per purpose.** Split a large effort into several focused files
  (e.g. `device-picker.md`, `package-filter.md`, `save-load.md`) rather than one
  giant plan. A plan should be readable in a couple of minutes.
- **Start from the template.** Copy `TEMPLATE.md` to `docs/plans/<short-slug>.md`
  and fill it in.
- **Get it approved before implementing.** The `add-zlog-feature` and
  `review-zlog-ui` skills require an approved plan before code changes.
- **Keep the status line current:** `Draft → Approved → In progress → Done`
  (or `Abandoned`, with a one-line reason).
- **Keep this index updated** — add a row when you create a plan.

For the prioritized, cross-release picture these plans execute against, see the
[project roadmap](../ROADMAP.md).

## Index

| Plan | Status | Summary |
|---|---|---|
| [network-log-source.md](network-log-source.md) | Done | TCP listener source — any socket-speaking process becomes a log source, no adb/file needed |
| [json-field-filter.md](json-field-filter.md) | Done (scope cut — see plan) | JSON auto-fields + a `field:` query token, closing the filter gap `regex-extract-columns.md` left open |
| [directory-glob-follow.md](directory-glob-follow.md) | Done | Follow the newest file matching a glob (filename-rotated logs, vs. inode-rotated in `file-follow.md`) |
| [docker-log-source.md](docker-log-source.md) | Done | Attach to a running Docker container's `docker logs -f` via the existing `LaunchReader` |
| [cross-tab-search.md](cross-tab-search.md) | Done | Search-All-Tabs dialog reusing `core/logfilter.py`'s existing headless predicate |
| [watch-webhook-notify.md](watch-webhook-notify.md) | Done | Native off-thread webhook POST on a watch-pattern hit, alongside the existing run-command action |
| [bookmark-note-export.md](bookmark-note-export.md) | Done | Multi-line bookmark notes + include them in CSV/JSON/HTML/PDF export (currently silently dropped) |
| [unparsed-level-hides-log.md](unparsed-level-hides-log.md) | Done | Status-bar note when a load comes back fully unparsed (the level-gate bug it was written for didn't reproduce) |
| [custom-log-format-editor.md](custom-log-format-editor.md) | Done | User-defined formats — `LogFormat`, per-tab choice, auto-detect, live-preview dialog (View → Log Formats…) |
| [custom-log-format-preset.md](custom-log-format-preset.md) | Draft — optional follow-up, blocked on sample lines | Ship one project's format as a built-in default, after the editor exists |
| [log-format-export-import.md](log-format-export-import.md) | Done | Export/Import buttons in the Log Formats dialog to save/share user-defined formats as JSON |
| [app-icon.md](app-icon.md) | Done | Real app icon (Terminal Caret concept) for the window, taskbar, and built `.exe` |
| [use-downloaded-adb.md](use-downloaded-adb.md) | Done | Settings button to explicitly use zLog's already-downloaded adb copy over a different one on PATH |
| [release-1.3.0.md](release-1.3.0.md) | Done | Cut the 1.3.0 release — app icon + adb Settings button; first release gated on CI instead of a local test run |
| [crash-symbolication.md](crash-symbolication.md) | Done | Deobfuscate Java/Kotlin (ProGuard/R8 mapping.txt) and symbolicate native (NDK addr2line) crash traces; new Symbol bar under the device bar |
| [release-1.4.0.md](release-1.4.0.md) | Done | Cut the 1.4.0 release — crash symbolication |
| [multi-line-entries.md](multi-line-entries.md) | Draft — deferred | Stack traces/payloads as one entry — recorded so the decision isn't re-litigated |
| [ui-toolbar-width-and-tab-labels.md](ui-toolbar-width-and-tab-labels.md) | Done | UI review: device bar hard-floors the window at ~1671px; "This PC" tab shows raw `local:dbwin` instead of a name |
| [ci-windows-job.md](ci-windows-job.md) | Done | Run CI on `windows-latest` too — 754 lines of Windows-only code currently never execute |
| [gitattributes-line-endings.md](gitattributes-line-endings.md) | Done | `.gitattributes` to stop CRLF/LF churn masking real diffs (prereq for the Windows CI job) |
| [release-1.1.1.md](release-1.1.1.md) | Done | Cut 1.1.1 — ships the fix for a shipped bug that makes the Windows flow unreachable |
| [release-1.2.0.md](release-1.2.0.md) | Done | Cut the 1.2.0 release — user-defined log formats + export/import |
| [architecture-doc-refresh.md](architecture-doc-refresh.md) | Done | ARCHITECTURE/ROADMAP/README describe none of `winlog`, `dbwin`, `file_follower`, `capture_controller`, `tabstate` |
| [main-window-drift.md](main-window-drift.md) | Done | `main_window.py` regrew to 3,581 lines — add a "where new UI goes" rule + two example extractions |
| [split-settings-tests.md](split-settings-tests.md) | Done | Split the 1,277-line settings test grab-bag by subject |
| [ci-shuffled-order.md](ci-shuffled-order.md) | Done | One CI job in shuffled order, to surface order-dependent tests deliberately |
| [ui-polish-adb-status.md](ui-polish-adb-status.md) | Done | UI review: Settings adb-path label clips mid-word; cold-start status message clobbers reopen-last with plugin count |
| [backlog.md](backlog.md) | Ideas | Candidate features to implement later (design sketches + effort) |
| [release-1.1.0.md](release-1.1.0.md) | Done | Cut the 1.1.0 release |
| [release-1.0.0.md](release-1.0.0.md) | Done | Cut the 1.0.0 release |
| [wrap-refit-on-resize.md](wrap-refit-on-resize.md) | Done | Re-fit wrapped rows when the viewport width changes (finish the wrap feature) |
| [density-modes.md](density-modes.md) | Done | Compact/Default/Comfortable row-padding presets (Settings → Log view) |
| [font-family-picker.md](font-family-picker.md) | Done | Pick the log's monospace font family in Settings → Appearance |
| [gutter-line-numbers.md](gutter-line-numbers.md) | Done | Optional left-gutter source-row numbers (Settings → Log view) |
| [filter-chips.md](filter-chips.md) | Done | Active query tokens as removable chips under the query bar |
| [bookmark-labels.md](bookmark-labels.md) | Done | Name bookmarks + a Bookmarks dock to jump between them |
| [large-file-progress.md](large-file-progress.md) | Done | Stream big `.log` opens in the background with a cancelable progress dialog |
| [crash-anr-detector.md](crash-anr-detector.md) | Done | Recognize FATAL EXCEPTION/ANR lines; status-bar badge + next/prev incident jump |
| [time-range-filter.md](time-range-filter.md) | Done | `since:`/`until:` query tokens bound the view to a time-of-day range |
| [isolate-toggle.md](isolate-toggle.md) | Done | One-click isolate to a row's pid+tag, toggles back to the prior query |
| [persistent-highlight-rules.md](persistent-highlight-rules.md) | Done | User term/regex → color rules, always highlighted regardless of active search |
| [jank-summary.md](jank-summary.md) | Done | View → Jank Summary: Choreographer skipped-frames aggregated by PID |
| [jump-to-same.md](jump-to-same.md) | Done | Jump to next/prev visible line with the same tag or PID (no filtering) |
| [duplicate-count.md](duplicate-count.md) | Done | Show ×N on collapsed duplicate lines instead of hiding them |
| [redaction-on-export.md](redaction-on-export.md) | Done | Opt-in masking of emails/IPs/tokens when saving/exporting |
| [stack-trace-folding.md](stack-trace-folding.md) | Done | Fold a Java exception's `at …` frames under its header, expandable |
| [clear-filters-button.md](clear-filters-button.md) | Done | Surface the orphaned "Clear filters" button on the filter row |
| [package-selector-from-log.md](package-selector-from-log.md) | Done | Log-driven package selector (proc: filter), two-way synced; retires the box's adb path |
| [level-full-names.md](level-full-names.md) | Done | `level:error`/`level:WARNING` etc. work like `level:E`, case-insensitive |
| [debounce-query-filter.md](debounce-query-filter.md) | Done | Fix typing lag: debounce the query bar + collapse ~9 proxy invalidates into 1 |
| [pause-follow-on-selection.md](pause-follow-on-selection.md) | Done | Auto-scroll only fires when at the bottom AND no row is selected |
| [inline-match-highlight.md](inline-match-highlight.md) | Done | Highlight the matched substring inside a row, not just the row tint (Highlight mode) |
| [goto-line-time.md](goto-line-time.md) | Done | Ctrl+G jumps to a line number or a timestamp |
| [exclude-pid-proc.md](exclude-pid-proc.md) | Done | `-pid:`/`-proc:` query negatives + right-click "Exclude PID/package" |
| [adb-connect-wifi.md](adb-connect-wifi.md) | Done | "Connect…" button runs `adb connect host:port` and refreshes devices |
| [custom-adb-path.md](custom-adb-path.md) | Done | Settings field to point zLog at a specific adb executable |
| [copy-as-html.md](copy-as-html.md) | Done | "Copy as HTML" clipboard action preserving level colors |
| [self-diagnostics-log.md](self-diagnostics-log.md) | Done | zLog logs its own behavior to a rotating zlog.log (banner, adb errors, excepthook); Help → Open Log Folder |
| [cli-tail.md](cli-tail.md) | Done | Headless `zlog --tail --filter '<query>'` streams filtered logcat to stdout (no GUI) |
| [dumpsys-snapshot.md](dumpsys-snapshot.md) | Done | File → Capture dumpsys… saves a one-shot device snapshot to a text file |
| [save-update-filter-button.md](save-update-filter-button.md) | Done | Context-aware Save/Update filter button on the filter row (left of Clear filters) |
| [preset-context-menu.md](preset-context-menu.md) | Done | Saved-filter right-click menu: Apply/Add/Edit/Rename/Delete (Name+Query editor); buttons removed |
| [query-autocomplete.md](query-autocomplete.md) | Done | Context-aware query-bar completion popup: keys + level names + live tag/pid/proc values |
| [timeline-histogram.md](timeline-histogram.md) | Done | Volume/error band above the log; click-to-seek (deferred bigger bet) |
| [sticky-header-line.md](sticky-header-line.md) | Done | Pin the selected/nearest-bookmark line at the top while scrolling |
| [regex-extract-columns.md](regex-extract-columns.md) | Done | Named-group regex extracts ad-hoc fields; detail-pane + summary first |
| [merged-multi-device.md](merged-multi-device.md) | Done | One view merging several device streams, tagged by source; device: filter |
| [query-token-highlight.md](query-token-highlight.md) | Done | Tint recognized tokens (level:/tag:/package:/pid:/proc:/-excl//re/) in the query bar |
| [perf-start-freeze.md](perf-start-freeze.md) | Done | Debounce counts + coalesce follow-scroll so Start on a busy device doesn't freeze |
| [device-picker.md](device-picker.md) | Done | Choose which connected device/emulator to stream from |
| [package-filter.md](package-filter.md) | Done | Filter the view to one app's process (package → PIDs) |
| [regex-search.md](regex-search.md) | Done | Match log lines with a regular expression |
| [save-load.md](save-load.md) | Done | Save the captured log to a file and reopen it offline |
| [theming-dark-mode.md](theming-dark-mode.md) | Done | Light/Dark themes with colors centralized in ui/theme.py |
| [pause-autoscroll.md](pause-autoscroll.md) | Done | Follow toggle for tail-following vs free scrolling |
| [live-pid-tracking.md](live-pid-tracking.md) | Done | Keep the package filter live across app restarts |
| [ui-column-polish.md](ui-column-polish.md) | Done | Sensible column widths; stop the Time column wrapping |
| [empty-state-and-polish.md](empty-state-and-polish.md) | Done | Empty-table placeholder + PID/TID align, row banding, button copy |
| [copy-to-clipboard.md](copy-to-clipboard.md) | Done | Copy selected rows to the clipboard (Ctrl+C, context menu) |
| [tag-highlight.md](tag-highlight.md) | Done | Assign a background color to a tag so its rows stand out |
| [settings-persistence.md](settings-persistence.md) | Done | Remember theme, window size, filters, and highlights across launches |
| [detail-pane.md](detail-pane.md) | Done | Panel showing the full wrapped text of the selected log line |
| [level-counts.md](level-counts.md) | Done | Status-bar tally of total lines and per-level counts |
| [column-visibility.md](column-visibility.md) | Done | Show/hide table columns from the View menu, persisted |
| [clear-on-start.md](clear-on-start.md) | Done | Optionally clear the log when starting a new stream |
| [save-filtered.md](save-filtered.md) | Done | Export only the currently visible (filtered) rows |
| [release-workflow.md](release-workflow.md) | Done | Automated Windows exe build & GitHub Release on v* tags |
| [clear-filters.md](clear-filters.md) | Done | Reset all filters (level, search, package) in one click |
| [remember-device.md](remember-device.md) | Done | Reselect the last-used device on relaunch |
| [case-sensitive-search.md](case-sensitive-search.md) | Done | Case-sensitive search toggle |
| [phase1-cleanup.md](phase1-cleanup.md) | Done | Pin ruff; centralize the regex-error tint |
| [refactor-main-window.md](refactor-main-window.md) | Done | Slim `main_window.py`'s `__init__` + declarative settings table |
| [tech-debt-refactor.md](tech-debt-refactor.md) | Done | Phased cleanup: UI test coverage, CI/Qt gap, duplicated adb error handling, controller extraction |
| [docs-and-deprecation-cleanup.md](docs-and-deprecation-cleanup.md) | Done | Doc sync + invalidateFilter deprecation fix |
| [jump-to-latest.md](jump-to-latest.md) | Done | Toolbar Top/Latest jump buttons, independent of Follow |
| [relative-time-column.md](relative-time-column.md) | Done | Toggle Time column: absolute / since-start / delta |
| [highlight-matches.md](highlight-matches.md) | Done | Highlight search matches instead of filtering (find mode) |
| [filter-presets.md](filter-presets.md) | Done | Save/re-apply named filter combos, persisted |
| [exclude-filter.md](exclude-filter.md) | Done | Hide lines matching an exclude term (negative filter) |
| [match-navigation.md](match-navigation.md) | Done | Step between search matches (next/prev, F3) |
| [showing-count.md](showing-count.md) | Done | Status bar shows visible-of-total when filtered |
| [bookmarks.md](bookmarks.md) | Done | Pin lines and jump between bookmarks |
| [toolbar-tidy.md](toolbar-tidy.md) | Done | Split the crowded filter row into scope + search rows |
| [font-zoom.md](font-zoom.md) | Done | Zoom log/detail text in/out (Ctrl+=/-/0), persisted |
| [mute-tag.md](mute-tag.md) | Done | Right-click to mute a tag/PID via the exclude filter |
| [search-history.md](search-history.md) | Done | Remember recent search terms in a dropdown |
| [menu-bar.md](menu-bar.md) | Done | Restore the File/View menu bar (drop the overflow button) |
| [two-bar-header.md](two-bar-header.md) | Done | Device bar over a dedicated full-width filter row |
| [package-bar.md](package-bar.md) | Done | Restore a visible package/process selector bar |
| [log-buffers.md](log-buffers.md) | Done | Choose adb logcat buffers (main/system/crash/radio/...) |
| [clear-device-buffer.md](clear-device-buffer.md) | Done | View action: adb logcat -c to wipe the device buffer |
| [tail-count.md](tail-count.md) | Done | Start streaming from the last N lines (adb logcat -T N) |
| [level-multiselect.md](level-multiselect.md) | Done | Show only specific levels, not just a min-level floor |
| [logcat-style-ui.md](logcat-style-ui.md) | Done | Android-Studio-style dense log view: query bar + icon rail + overflow |
| [docs-sync-redesign.md](docs-sync-redesign.md) | Done | Sync GUIDE/README/CLAUDE/ARCHITECTURE + screenshots to the redesign |
| [ui-combo-selection-contrast.md](ui-combo-selection-contrast.md) | Done | Legible hover/selected text in combo-box dropdowns (both themes) |
| [log-text-contrast.md](log-text-contrast.md) | Done | Darker metadata columns + always-visible level chip on selected rows |
| [ring-buffer-cap.md](ring-buffer-cap.md) | Done | Cap the master list to the last N lines (bounded memory) |
| [clear-device-button.md](clear-device-button.md) | Done | Device-bar button to wipe the device logcat buffer (adb logcat -c) |
| [single-header-bar.md](single-header-bar.md) | Done | Device + package controls on one bar, split by a vertical divider |
| [ctrl-wheel-zoom.md](ctrl-wheel-zoom.md) | Done | Ctrl+mouse-wheel zooms the log/detail text (reuses _zoom) |
| [clear-device-clears-view.md](clear-device-clears-view.md) | Done | Clear device also empties the view so the action is visible |
| [readable-log-font.md](readable-log-font.md) | Done | Readable monospace family chain + 11pt base for the log |
| [smart-follow.md](smart-follow.md) | Done | Follow auto-pauses when you scroll up, resumes at the bottom |
| [checkbox-checked-visual.md](checkbox-checked-visual.md) | Done | Checkboxes show a filled accent box when checked (native glyph was suppressed) |
| [robust-parsing.md](robust-parsing.md) | Done | Parse threadtime/time/brief/tag formats; raw fallback for odd lines |
| [min-level-selector.md](min-level-selector.md) | Done | Visible min-level dropdown on the filter row (coexists with query level:) |
| [pause-resume.md](pause-resume.md) | Done | Pause freezes the view (adb keeps running); Resume flushes buffered lines |
| [auto-reconnect.md](auto-reconnect.md) | Done | Resume the stream after a device drop, from the last timestamp (no re-dump) |
| [export-formats.md](export-formats.md) | Done | File → Export the visible log to CSV / JSON / HTML |
| [copy-variants.md](copy-variants.md) | Done | Right-click: Copy as Markdown / Copy message only |
| [open-recent.md](open-recent.md) | Done | File → Open Recent list of recently opened/saved logs (persisted) |
| [reopen-last.md](reopen-last.md) | Done | Opt-in View toggle: reopen the most-recent log on launch |
| [session-bundles.md](session-bundles.md) | Done | Save/Open a .zsession: log + query + highlights + bookmarks together |
| [autosave-capture.md](autosave-capture.md) | Done | Opt-in autosave of live capture to disk, size-capped with one .1 rollover |
| [severity-navigation.md](severity-navigation.md) | Done | F2/Shift+F2 jump to next/prev warning-or-above line (wraps) |
| [tag-summary.md](tag-summary.md) | Done | View → Tag Summary dialog (tags by count); double-click to filter |
| [remember-splitter.md](remember-splitter.md) | Done | Persist the log/detail splitter position across launches |
| [scrollbar-heat.md](scrollbar-heat.md) | Done | Error-position ticks on the log scrollbar (debounced, bucketed) |
| [collapse-repeats.md](collapse-repeats.md) | Done | View toggle: hide consecutive duplicate lines (proxy gate) |
| [error-sparkline.md](error-sparkline.md) | Done | Status-bar sparkline of error density over the recent tail |
| [command-palette.md](command-palette.md) | Done | Ctrl+K fuzzy command palette over the menus |
| [watch-pattern.md](watch-pattern.md) | Done | Notify (tray/beep) when a captured line matches a watch pattern |
| [diff-captures.md](diff-captures.md) | Done | File → Diff Against File: unified colored diff (normalized keys) |
| [plugin-colorizers.md](plugin-colorizers.md) | Done | Load user colorize(entry) plugins to tint rows; View → Reload Plugins |
| [new-window.md](new-window.md) | Done | File → New Window: independent second window for concurrent device streams |
| [device-tabs.md](device-tabs.md) | Done | Tabbed concurrent device streams (LogSession re-rooting + tab bar) |
| [saved-filters-sidebar.md](saved-filters-sidebar.md) | Done | Left dock listing saved filter presets; Save/Delete + double-click apply |
| [preset-edit.md](preset-edit.md) | Done | Preview a saved filter (summary + tooltip); Update-to-current + Rename |
| [preset-save-full-query.md](preset-save-full-query.md) | Done | Presets store the raw query text so tag:/-exclude tokens survive save/apply |
| [level-query-sync.md](level-query-sync.md) | Done | Level dropdown ↔ query level: token stay in sync both ways |
| [process-name-column.md](process-name-column.md) | Done | Optional PID→process/package name column (adb ps + Start proc), like Android Studio |
| [auto-size-columns.md](auto-size-columns.md) | Superseded | (replaced by fixed-columns-middle-elide) |
| [fixed-columns-middle-elide.md](fixed-columns-middle-elide.md) | Done | Fixed column widths; Tag/Process middle-elide; Time kept full width |
| [message-min-half.md](message-min-half.md) | Done | Message keeps ≥50% of the row; Tag/Process shrink to fit, Time/PID/Level stay full |
| [settings-dialog.md](settings-dialog.md) | Done | Tabbed Settings dialog (top-bar entry); View menu decluttered to commands only |
| [quick-filter-pid-package.md](quick-filter-pid-package.md) | Done | Right-click Filter to… PID / Package (pid: and proc: query tokens) |
| [wrap-messages.md](wrap-messages.md) | Done | Optional multi-line wrap of long messages in the log list (Settings → Log view) |
| [open-in-new-tab.md](open-in-new-tab.md) | Done | Open Log / Open Recent open in a new tab (reuse an idle one); + button on the tab bar starts a fresh recording tab |
| [windows-debug-output.md](windows-debug-output.md) | Done | Capture any Windows app's OutputDebugString stream (DebugView-style), tagged by PID/process |
| [windows-app-focus.md](windows-app-focus.md) | Done | Process picker to focus one Windows app + File → Launch App… (captures its stdout/stderr and debug output) |
| [main-window-split.md](main-window-split.md) | Done | Split main_window.py: extract construction into build.py/menus.py, unify the 4 reader-start paths behind a CaptureController |
| [file-follow.md](file-follow.md) | Done | Follow a log file live (tail -f), incl. rotation/truncation — cross-platform |
| [windows-event-log.md](windows-event-log.md) | Done | Stream Windows Event Log channels (Application/System/Security) as a source |
| [etw-tracing.md](etw-tracing.md) | Abandoned | ETW real-time provider tracing — too risky for the payoff right now; restart if a real need shows up |
| [persist-tabs.md](persist-tabs.md) | Done | Reopen the previous session's tabs (files + queries) on launch |
| [theme-editor.md](theme-editor.md) | Done | Edit theme colors and save a custom theme |
| [watch-run-command.md](watch-run-command.md) | Done | Watch action: run a command on a hit (argv-only, no shell) |
| [pdf-export.md](pdf-export.md) | Done | Export the filtered log to PDF via the existing HTML exporter |
| [tab-polish.md](tab-polish.md) | Done | Tab state marker + line count, drag-reorder, close-while-recording guard |
| [local-source-in-device-box.md](local-source-in-device-box.md) | Done | Pick "This PC" in the device box and press Start to capture Windows debug output |
| [persist-last-launch.md](persist-last-launch.md) | Done | Remember the last Launch App… program/args/cwd across zLog restarts |
| [column-header-labels.md](column-header-labels.md) | Done | Thin label strip above the log showing each segment's name (Time/PID·TID/Tag/Lvl/Message) |
| [auto-hide-empty-columns.md](auto-hide-empty-columns.md) | Done | Auto-hide PID·TID/Tag segments when a capture never populates them; show once it does |
| [prefer-newly-connected-device.md](prefer-newly-connected-device.md) | Done | Refresh selects a newly-plugged-in device over the remembered one |
| [device-list-refresh-race.md](device-list-refresh-race.md) | Done | Retry `adb devices` once when it comes back empty right after connecting a phone |
| [saved-filters-width.md](saved-filters-width.md) | Done | Smaller initial width for the Saved Filters left dock |
| [retire-browse-picker.md](retire-browse-picker.md) | Done | Replace the App row's Browse… button with Launch App…; retire the process picker |
| [unify-app-filter.md](unify-app-filter.md) | Done | One app filter: Load offers log-seen + running processes; Focus App becomes Browse… |
| [fix-follow-scroll-flake.md](fix-follow-scroll-flake.md) | Abandoned | Superseded — fixed at the root in 519f9c5 rather than loosening the test |
| [usable-without-adb.md](usable-without-adb.md) | Done | Bug: with no adb installed, refresh_devices returns early so "This PC" never lists and Start is dead |
| [bundle-adb.md](bundle-adb.md) | Done | Offer to fetch adb when missing (licensing rules out bundling); README covers manual install |
| [ui-header-refresh.md](ui-header-refresh.md) | Approved | UI review 2026-12: one primary Start/Stop, quiet header buttons, symbol row into a Symbols popup, simpler App group |
| [ui-chrome-refresh.md](ui-chrome-refresh.md) | In progress | UI review 2026-12: visible field borders (Dark), Fusion base, Saved Filters/detail pane only when useful, adb-missing empty state |
