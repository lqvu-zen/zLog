# zLog behaviour map

`CLAUDE.md` and `docs/ARCHITECTURE.md` say how zLog is built. This file says **what must keep working, and everywhere it shows up.**

Each entry is one line the user would recognise, **every surface** it appears on, and the test that guards it, or **untested**.

## How to use it

- **Before you change an area, read its entries.** Check each surface listed.
- **A fix adds or updates its entry and its test.** Put the issue number in the behaviour text.
- **A feature adds its entries** in the same change.
- **Test names are exact:** `<test file>::<test>`. A bare file means every test in it applies.
- Where a test covers only some surfaces, the Guarded-by cell says which.
- When the map grows too large to read whole, split it into `docs/behaviour/` with an `## Areas` table here.

## Surfaces

| Code | Surface |
| --- | --- |
| **W** | the main window |
| **CLI** | `zlog --tail` |
| **X** | saved, exported and copied output |

## 1. Parsing

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **PA-01** threadtime, time, brief and tag logcat lines are split into fields. | W CLI X | `tests/test_parser.py` |
| **PA-02** An unrecognised line is kept whole, never dropped. | W CLI X | `tests/test_parser.py::test_unparsed_line_keeps_full_text_in_message` |
| **PA-03** A user-defined log format fills the fields; the built-ins win first. | W | `tests/test_logformat.py`, `tests/test_parser.py::test_builtins_tried_first_survive_a_greedy_user_format` |

## 2. Sources

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **SO-01** adb logcat streams with the chosen device, buffers and tail count. | W CLI | `tests/test_reader.py`, `tests/test_cli.py::test_run_tail_filters_stream_to_out` |
| **SO-02** A newly connected device is preferred; the remembered one otherwise. | W | `tests/test_device_controller.py` |
| **SO-03** A dropped device stream resumes from the last timestamp. | W | `tests/test_main_window_settings.py::test_last_time_tracked_and_reconnect_resumes` |
| **SO-04** zLog works without adb, offering to fetch it once, never at startup. | W | `tests/test_adb_setup_prompt.py`, `tests/test_main_window_adb.py` |
| **SO-05** This PC captures Windows debug output. | W | `tests/test_dbwin.py`, `tests/test_main_window_dbwin.py` (live capture **untested**) |
| **SO-06** A Windows Event Log channel streams. | W | `tests/test_winevent.py`, `tests/test_main_window_evtlog.py` (live subscription **untested**) |
| **SO-07** A launched app's stdout and stderr are captured and Stop ends it. | W | `tests/test_launcher.py` |
| **SO-08** A followed file survives truncation and rotation; partial lines wait. | W | `tests/test_file_follower.py` |
| **SO-09** A followed folder switches to the newest matching file. | W | `tests/test_dir_follower.py` |
| **SO-10** A TCP listener streams one connection, loopback unless remote is ticked. | W | `tests/test_net_reader.py`, `tests/test_network_source.py` |
| **SO-11** A running Docker container can be attached. | W | `tests/test_docker_source.py`, `tests/test_containers.py` |

## 3. Filtering and search

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **FI-01** The query bar's tokens (level, tag, pid, proc, exclude, regex, since, until, device) narrow the view. | W | `tests/test_query.py`, `tests/test_log_model.py` |
| **FI-02** `--filter` uses the same query language (level, tag, pid, search, exclude, regex). | CLI | `tests/test_cli.py` |
| **FI-03** An invalid regex keeps the previous filter. | W | `tests/test_log_model.py::test_exclude_invalid_regex_keeps_previous` |
| **FI-04** Level dropdown and `level:` token stay in sync. | W | `tests/test_main_window_settings.py::test_min_level_dropdown_and_query_stay_in_sync` |
| **FI-05** Highlight mode tints matches and hides nothing. | W | `tests/test_log_model.py::test_highlight_does_not_filter` |
| **FI-06** Saved filters can be added, applied, updated, renamed, cloned and deleted, and persist. | W | `tests/test_main_window_presets.py` |
| **FI-07** Search All Tabs finds and jumps to a match in another tab. | W | `tests/test_cross_tab_search.py`, `tests/test_main_window_tabs.py::test_search_all_tabs_jumps_to_matching_tab` |

## 4. Viewing

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **VI-01** Follow tails new lines only when at the bottom with no row selected. | W | `tests/test_follow_scroll.py` |
| **VI-02** Large captures stay responsive; the line limit keeps the last N. | W | `tests/test_perf.py`, `tests/test_log_model.py::test_max_rows_trims_to_last_n` |
| **VI-03** Bookmarks, notes and incident jumps survive trimming. | W | `tests/test_log_model.py::test_bookmark_labels_survive_ring_buffer_trim`, `tests/test_log_model.py::test_max_rows_remaps_incidents` |
| **VI-04** Loaded mappings and symbols deobfuscate crash traces. | W X | `tests/test_symbolicate.py`, `tests/test_log_delegate_symbolicate.py` |
| **VI-05** Every theme is complete and custom themes persist. | W | `tests/test_theme.py`, `tests/test_main_window_settings.py::test_custom_theme_round_trips_through_settings` |

## 5. Tabs, settings and files

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **ST-01** Tabs capture independently; closing a streaming tab asks first. | W | `tests/test_capture_controller.py`, `tests/test_main_window_tabs.py::test_closing_a_streaming_tab_asks_first` |
| **ST-02** Restored tabs come back with their queries and never restart a live stream. | W | `tests/test_main_window_tabs.py::test_tabs_come_back_with_their_queries`, `tests/test_main_window_tabs.py::test_streaming_tab_is_not_resurrected_as_a_stream` |
| **ST-03** Settings round-trip; a missing or corrupt file falls back to defaults. | W | `tests/test_settings.py`, `tests/test_main_window_settings.py::test_settings_round_trip` |
| **ST-04** A saved log reopens as it was. | X | `tests/test_session.py` |
| **ST-05** A session bundle restores bookmarks and labels, including older bundles. | X | `tests/test_bundle.py` |
| **ST-06** CSV, JSON, HTML and PDF export the visible rows, escaped, with notes. | X | `tests/test_export.py`, `tests/test_pdf_export.py` |
| **ST-07** Redaction masks emails, IPs and tokens in output when on. | X | `tests/test_redact.py`, `tests/test_main_window_settings.py::test_redact_toggle_drives_maybe_redact` |
| **ST-08** A watch hit runs its command without a shell and posts its webhook, throttled. | W | `tests/test_watch_action.py`, `tests/test_webhook_sender.py` |

## Escapes

Every bug found after a release gets one line here, in the same change as its fix: "#NN (vX.Y.Z): should have been caught by <check>; added <test / map entry>".

## Harness escapes

A process rule broken by a session gets one line here: what happened, and the guard case or permission rule that now stops it. A new `deny` or `ask` rule needs the maintainer's approval.

---

## Untested: backlog

- SO-05: live debug-output capture.
- SO-06: live Event Log subscription.
- The built Windows executable: only the maintainer's release checklist.
