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
| **PA-01** threadtime, time, brief and tag logcat lines are split into fields, and so are threadtime lines saved with the thread ID missing. | W CLI X | `tests/test_parser.py`, `tests/test_parser.py::test_line_saved_without_a_thread_id_keeps_its_fields` |
| **PA-02** An unrecognised line is kept whole, never dropped. | W CLI X | `tests/test_parser.py::test_unparsed_line_keeps_full_text_in_message` |
| **PA-03** A user-defined log format fills the fields; the built-ins win first. | W | `tests/test_logformat.py`, `tests/test_parser.py::test_builtins_tried_first_survive_a_greedy_user_format` |
| **PA-04** An iPhone log line is split into time, pid, thread ID, level, tag and message; a message with line breaks becomes one row per line; a line that can't be read is kept whole; a saved iPhone row reopens with the same fields. | W | `tests/test_ioslog.py`, `tests/test_ioslog.py::test_a_saved_row_reopens_with_its_fields`, `tests/test_ioslog.py::test_an_unreadable_line_stays_one_row` |

## 2. Sources

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **SO-01** adb logcat streams with the chosen device, buffers and tail count. | W CLI | `tests/test_reader.py`, `tests/test_cli.py::test_run_tail_filters_stream_to_out` |
| **SO-02** A newly connected device is preferred; the remembered one otherwise. A device picked by hand stays picked after Refresh. A remembered iPhone is selected once it is listed, and is not forgotten when zLog closes before that. | W | `tests/test_device_controller.py`, `tests/test_main_window_ios.py::test_a_second_refresh_keeps_a_keyboard_pick`, `tests/test_main_window_ios.py::test_a_remembered_iphone_is_selected_at_launch`, `tests/test_main_window_ios.py::test_quitting_before_the_list_arrives_keeps_the_remembered_iphone`, `tests/test_main_window_ios.py::test_an_android_device_started_before_the_list_stays_selected` |
| **SO-03** A dropped Android stream resumes from the last timestamp. A dropped iPhone resumes with new lines only, and the status bar says the lines logged while it was away are missing; after Stop it does not resume. | W | `tests/test_main_window_settings.py::test_last_time_tracked_and_reconnect_resumes`, `tests/test_main_window_ios.py::test_an_iphone_that_drops_comes_back_with_new_lines`, `tests/test_main_window_ios.py::test_a_background_iphone_tab_comes_back_without_moving_the_picker`, `tests/test_main_window_ios.py::test_a_listing_begun_before_the_drop_does_not_resume`, `tests/test_main_window_ios.py::test_stop_while_waiting_does_not_resume` |
| **SO-04** zLog works without adb, offering to fetch it once, never at startup; Device Files… offers it too, and its Refresh uses an adb that has since become available. While adb is missing, the empty view and the status bar offer Get adb…, until Stop, Refresh or a new path finds it; the empty view does not while an iPhone is listed. | W | `tests/test_adb_setup_prompt.py`, `tests/test_main_window_adb.py`, `tests/test_empty_state.py`, `tests/test_file_explorer.py::test_a_missing_adb_offers_to_fetch_it`, `tests/test_file_explorer.py::test_refresh_uses_an_adb_that_became_available`, `tests/test_main_window_ios.py::test_a_listed_iphone_replaces_the_missing_adb_message` |
| **SO-05** This PC captures Windows debug output. | W | `tests/test_dbwin.py`, `tests/test_main_window_dbwin.py` (live capture **untested**) |
| **SO-06** A Windows Event Log channel streams. | W | `tests/test_winevent.py`, `tests/test_main_window_evtlog.py` (live subscription **untested**) |
| **SO-07** A launched app's stdout and stderr are captured and Stop ends it. | W | `tests/test_launcher.py` |
| **SO-08** A followed file survives truncation and rotation; partial lines wait. | W | `tests/test_file_follower.py` |
| **SO-09** A followed folder switches to the newest matching file. | W | `tests/test_dir_follower.py` |
| **SO-10** A TCP listener streams one connection at a time, loopback unless remote is ticked; a sender that reconnects right after disconnecting is accepted; a second sender is rejected with a message while the first keeps streaming; a failed bind stops only its own tab and says why. | W | `tests/test_net_reader.py`, `tests/test_network_source.py::test_rejected_second_sender_leaves_the_first_streaming`, `tests/test_network_source.py` |
| **SO-11** A running Docker container can be attached. | W | `tests/test_docker_source.py`, `tests/test_containers.py` |
| **SO-12** One button starts and stops the active tab's capture; it says Stop for every source, a merged view and a dropped device. Closing zLog stops an iPhone streaming in any tab. | W | `tests/test_header.py`, `tests/test_file_follower.py`, `tests/test_dir_follower.py`, `tests/test_main_window_evtlog.py`, `tests/test_main_window_ios.py::test_start_streams_the_iphone_into_the_active_tab`, `tests/test_main_window_ios.py::test_closing_zlog_stops_an_iphone_in_a_background_tab`, `tests/test_main_window_ios.py::test_stop_works_after_the_palette`, `tests/test_main_window_ios.py::test_closing_zlog_after_the_palette_stops_an_iphone_in_a_background_tab` |
| **SO-13** An Android phone's saved crash reports are listed, read and saved without freezing the window; none saved, no device and a refused read each say so. Greyed out for This PC and an iPhone. | W X | `tests/test_adb_crash_reports.py`, `tests/test_crash_reports_dialog.py`, `tests/test_main_window_ios.py::test_no_adb_command_ever_carries_an_iphone` (reading from a real phone **untested**) |
| **SO-14** A phone's folders are browsed from an app, from storage or by a typed path without freezing the window; empty, refused, partly read, missing and disconnected each say so. Greyed out for This PC and an iPhone. | W | `tests/test_adb_device_files.py`, `tests/test_file_explorer.py::test_an_apps_files_are_listed_and_folders_open`, `tests/test_file_explorer.py::test_the_place_the_app_and_the_path_follow_what_is_shown`, `tests/test_file_explorer.py::test_no_app_empty_refused_and_partly_read_each_say_so`, `tests/test_file_explorer.py::test_the_window_stays_responsive_while_listing_and_copying`, `tests/test_file_explorer.py::test_no_device_says_to_select_one`, `tests/test_file_explorer.py::test_the_action_opens_raises_and_replaces_the_window`, `tests/test_main_window_dbwin.py::test_adb_only_controls_disable_for_local_source`, `tests/test_main_window_ios.py::test_no_adb_command_ever_carries_an_iphone` (on a real phone **untested**) |
| **SO-15** Chosen files and folders are copied from a phone byte for byte, with progress and Cancel; nothing on the PC is overwritten, nothing lands outside the chosen folder, and no partial file is left by a cancel, a failure or closing. | W | `tests/test_adb_device_files.py`, `tests/test_file_explorer.py::test_a_whole_folder_is_copied_byte_for_byte`, `tests/test_file_explorer.py::test_hostile_names_write_nothing_outside_the_folder`, `tests/test_file_explorer.py::test_names_windows_rejects_are_changed`, `tests/test_file_explorer.py::test_a_clash_keeps_both`, `tests/test_file_explorer.py::test_a_refused_folder_is_listed_and_not_created`, `tests/test_file_explorer.py::test_cancelling_a_copy_leaves_finished_files_only`, `tests/test_file_explorer.py::test_closing_mid_copy_stops_it_and_leaves_no_partial_file`, `tests/test_file_explorer.py::test_closing_zlog_mid_copy_leaves_no_partial_file`, `tests/test_file_explorer.py::test_items_that_were_not_copied_are_listed`, `tests/test_file_explorer.py::test_one_copied_file_can_be_opened` (on a real phone **untested**) |
| **SO-16** File → Set up iPhone… (Windows only, also in the palette) shows whether go-ios and Apple's device service are ready, and downloads go-ios only when asked, with progress and Cancel; a wrong hash, an unsafe archive, a failure or a cancel installs nothing; closing zLog exits cleanly even when the download or the check is stalled; the folder in Settings wins over the downloaded copy; nothing runs or asks at launch. | W | `tests/test_iostool.py`, `tests/test_iostool.py::test_the_settings_folder_wins_over_a_downloaded_copy`, `tests/test_adb_fetcher.py::test_go_ios_is_unpacked_into_its_folder`, `tests/test_adb_fetcher.py::test_go_ios_with_a_wrong_hash_installs_nothing`, `tests/test_adb_fetcher.py::test_a_go_ios_entry_outside_its_folder_is_refused`, `tests/test_adb_fetcher.py::test_cancelling_the_go_ios_download_installs_nothing`, `tests/test_adb_fetcher.py::test_cancelling_while_go_ios_unpacks_installs_nothing`, `tests/test_adb_fetcher.py::test_an_archive_without_the_program_reports_an_error`, `tests/test_adb_fetcher.py::test_an_unpack_that_fails_midway_leaves_no_program`, `tests/test_ios_setup_dialog.py::test_each_line_says_ready_or_missing`, `tests/test_ios_setup_dialog.py::test_a_settings_folder_without_the_program_is_named`, `tests/test_ios_setup_dialog.py::test_a_finished_download_turns_the_line_to_ready`, `tests/test_ios_setup_dialog.py::test_a_download_shows_its_progress`, `tests/test_ios_setup_dialog.py::test_a_failed_download_says_why_and_can_be_tried_again`, `tests/test_ios_setup_dialog.py::test_a_wrong_hash_installs_nothing`, `tests/test_ios_setup_dialog.py::test_cancelling_a_download_installs_nothing`, `tests/test_ios_setup_dialog.py::test_closing_during_a_download_installs_nothing`, `tests/test_ios_setup_dialog.py::test_closing_zlog_during_a_download_installs_nothing`, `tests/test_ios_setup_dialog.py::test_closing_zlog_while_a_job_is_stalled_exits_cleanly`, `tests/test_ios_setup_dialog.py::test_launching_without_go_ios_asks_nothing_and_starts_nothing`, `tests/test_ios_setup_dialog.py::test_the_action_is_in_file_and_the_palette_only_on_windows`, `tests/test_settings_dialog.py::test_the_iphone_tool_folder_shows_only_where_supported_and_is_always_kept`, `tests/test_settings_dialog.py::test_settings_offers_the_iphone_tool_folder_only_on_windows`, `tests/test_settings_dialog.py::test_the_iphone_tool_folder_survives_a_relaunch` (the real download and a real Apple service **untested**) |
| **SO-17** An iPhone's log streams through go-ios, which only runs read-only commands; unplugging ends the stream, other failures say why, and stopping leaves no process behind. | W | `tests/test_ios_reader.py`, `tests/test_ios_tool.py` (on a real iPhone **untested**) |
| **SO-18** With go-ios set up, iPhones are listed by name after Android devices and before This PC, at launch and on Refresh, without blocking the window; an untrusted one says to tap Trust and can't be started; a failed listing says why and keeps the picker; an adb failure stays shown beside a listed iPhone; no label shows the phone's ID. Start streams an iPhone into the active tab. Clear device, its View action, Wi-Fi…, Capture dumpsys, Crash Reports and Device Files are greyed out and no `adb` command is given an iPhone; the merged view leaves iPhones out. A go-ios that never answers ends with zLog, and without go-ios nothing runs. | W | `tests/test_main_window_ios.py`, `tests/test_ios_tool.py`, `tests/test_devices.py::test_iphone_labels_never_show_the_serial`, `tests/test_device_controller.py`, `tests/test_main_window_ios.py::test_iphones_are_listed_between_android_and_this_pc`, `tests/test_main_window_ios.py::test_an_untrusted_iphone_cannot_be_started`, `tests/test_main_window_ios.py::test_no_adb_command_ever_carries_an_iphone`, `tests/test_main_window_ios.py::test_this_pc_greys_the_view_menu_action_too`, `tests/test_main_window_ios.py::test_a_failing_listing_keeps_the_picker`, `tests/test_main_window_ios.py::test_a_broken_adb_stays_reported_beside_a_listed_iphone`, `tests/test_main_window_ios.py::test_a_go_ios_that_never_answers_blocks_nothing_and_ends_with_zlog`, `tests/test_main_window_ios.py::test_without_go_ios_nothing_runs_and_the_picker_is_as_before`, `tests/test_main_window_ios.py::test_the_merged_view_leaves_iphones_out`, `tests/test_main_window_ios.py::test_a_reader_error_stops_only_its_own_tab_and_runs_no_adb`, `tests/test_main_window_ios.py::test_refresh_lists_an_iphone_after_the_palette` (on a real iPhone **untested**) |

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
| **FI-08** The Saved Filters sidebar stays hidden until the first save, then follows the user's choice to open or close it. | W | `tests/test_main_window_presets.py::test_dock_is_hidden_on_a_fresh_profile_and_shown_by_the_first_save`, `tests/test_main_window_presets.py::test_closing_the_dock_survives_a_save_and_a_restart`, `tests/test_main_window_presets.py::test_dock_opened_from_the_menu_survives_a_restart_without_presets` |
| **FI-09** The App box filters on pick or Enter, and clearing it removes the filter. It and `proc:` also narrow an iPhone's log. | W | `tests/test_package_selector.py`, `tests/test_main_window_ios.py::test_proc_and_the_app_box_narrow_an_iphone_log` |
| **FI-10** The match count and chevrons sit inside the query box only with free text; F3 and Shift+F3 step. | W | `tests/test_match_nav.py`, `tests/test_main_window_settings.py::test_match_navigation` |

## 4. Viewing

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **VI-01** Follow tails new lines only when at the bottom with no row selected. | W | `tests/test_follow_scroll.py` |
| **VI-02** Large captures stay responsive; the line limit keeps the last N. | W | `tests/test_perf.py`, `tests/test_log_model.py::test_max_rows_trims_to_last_n` |
| **VI-03** Bookmarks, notes and incident jumps survive trimming. | W | `tests/test_log_model.py::test_bookmark_labels_survive_ring_buffer_trim`, `tests/test_log_model.py::test_max_rows_remaps_incidents` |
| **VI-04** Loaded mappings and symbols deobfuscate crash traces in the log and in fetched crash reports; they are loaded and removed in the Symbols popup, and its button shows when something is loaded. | W X | `tests/test_symbolicate.py`, `tests/test_log_delegate_symbolicate.py`, `tests/test_main_window_symbolicate.py`, `tests/test_symbols_popup.py`, `tests/test_crash_reports_dialog.py::test_a_mapping_changes_shown_and_saved_text`, `tests/test_crash_reports_dialog.py::test_a_native_frame_shows_its_symbol_without_asking_the_phone_for_its_abi`, `tests/test_crash_reports_dialog.py::test_a_report_does_not_change_the_symbols_of_the_live_log`, `tests/test_crash_reports_dialog.py::test_reports_with_different_abis_keep_their_own_symbols`, `tests/test_native_trace.py::test_resolving_a_frame_keeps_its_build_id`, `tests/test_native_trace.py::test_a_frame_with_a_symbol_is_left_alone`, `tests/test_native_trace.py::test_a_library_name_is_read_whole`, `tests/test_native_trace.py::test_an_offset_frame_with_a_symbol_is_left_alone`, `tests/test_native_trace.py::test_a_symbol_starting_with_offset_is_left_alone`, `tests/test_native_trace.py::test_part_of_a_file_name_is_not_taken_for_the_library` |
| **VI-05** Every theme is complete and custom themes persist; one saved before a new color existed loads with a fallback. | W | `tests/test_theme.py`, `tests/test_theme_io.py`, `tests/test_theme.py::test_primary_button_text_is_readable_in_every_theme`, `tests/test_theme_io.py::test_old_theme_borrows_the_primary_button_colors_from_its_selection`, `tests/test_main_window_settings.py::test_custom_theme_round_trips_through_settings` |
| **VI-06** Every field has a visible border (3:1 in the built-in themes) and a focus border; the theme editor warns about a faint one. | W | `tests/test_theme.py::test_field_borders_stand_out_in_every_theme`, `tests/test_theme.py::test_stylesheet_paints_the_field_border_and_focus_border`, `tests/test_theme.py::test_invalid_regex_tint_keeps_the_field_border`, `tests/test_theme_editor.py::test_faint_field_border_warns_and_a_strong_one_clears_it`, `tests/test_app_style.py` |
| **VI-07** Details stay collapsed until a line is selected, a click selects only that line, and a height the user set is restored. | W | `tests/test_detail_pane.py`, `tests/test_detail_pane.py::test_a_shaky_click_near_the_bottom_selects_only_that_line` |
| **VI-08** The status bar shows each level's count behind its letter chip, with a spoken summary. | W | `tests/test_level_summary_widget.py`, `tests/test_summary.py` |
| **VI-09** An empty log view says what to do next: idle, adb missing, capturing (one device or a merged view), disconnected or filtered to nothing. While an iPhone is listed, a missing adb is not what it says. | W | `tests/test_empty_state.py`, `tests/test_empty_state.py::test_a_listed_iphone_hides_that_adb_is_missing`, `tests/test_main_window_ios.py::test_a_listed_iphone_replaces_the_missing_adb_message` |
| **VI-10** Double-clicking a stack-trace header folds or unfolds its trace, repeatedly and while lines arrive; if the details are collapsed they stay so, and one click still opens them. Fold Stack Traces does it for every trace. Neither crashes with a line selected. | W | `tests/test_detail_pane.py::test_double_clicking_a_fold_header_folds_it_anywhere_in_the_log`, `tests/test_detail_pane.py::test_folding_every_trace_from_the_menu_with_a_line_selected`, `tests/test_detail_pane.py::test_one_click_on_a_fold_header_expands_once_a_double_click_is_ruled_out`, `tests/test_log_model.py::test_folding_announces_the_layout_change_before_making_it` |
| **VI-11** Only the Start / Stop button is filled; the other header buttons are flat and their icons follow the theme. | W | `tests/test_header.py`, `tests/test_icons.py` |

## 5. Tabs, settings and files

| Behaviour | Surfaces | Guarded by |
| --- | --- | --- |
| **ST-01** Tabs capture independently; closing a streaming tab asks first. | W | `tests/test_capture_controller.py`, `tests/test_main_window_tabs.py::test_closing_a_streaming_tab_asks_first` |
| **ST-02** Restored tabs come back with their queries and never restart a live stream. | W | `tests/test_main_window_tabs.py::test_tabs_come_back_with_their_queries`, `tests/test_main_window_tabs.py::test_streaming_tab_is_not_resurrected_as_a_stream` |
| **ST-03** Settings round-trip; a missing or corrupt file falls back to defaults. | W | `tests/test_settings.py`, `tests/test_settings.py::test_settings_from_v1_4_0_load_without_an_iphone_tool_folder`, `tests/test_main_window_settings.py::test_settings_round_trip`, `tests/test_main_window_presets.py::test_dock_ignores_a_saved_choice_that_is_not_a_bool` |
| **ST-04** A saved log reopens as it was; a missing pid or thread ID comes back as 0. | X | `tests/test_session.py`, `tests/test_session.py::test_row_without_thread_id_reopens_with_its_fields` |
| **ST-05** A session bundle restores bookmarks and labels, including older bundles. | X | `tests/test_bundle.py`, `tests/test_bundle.py::test_row_without_thread_id_survives_a_bundle` |
| **ST-06** CSV, JSON, HTML and PDF export the visible rows, escaped, with notes. | X | `tests/test_export.py`, `tests/test_pdf_export.py` |
| **ST-07** Redaction masks emails, IPs and tokens in output when on. | X | `tests/test_redact.py`, `tests/test_main_window_settings.py::test_redact_toggle_drives_maybe_redact`, `tests/test_crash_reports_dialog.py::test_redact_masks_the_saved_report` |
| **ST-08** A watch hit runs its command without a shell and posts its webhook, throttled. | W | `tests/test_watch_action.py`, `tests/test_webhook_sender.py` |
| **ST-09** Settings opens from File, Ctrl+, and the command palette, which also lists Device Files. | W | `tests/test_settings_dialog.py::test_view_menu_decluttered_and_palette_parity`, `tests/test_settings_dialog.py::test_settings_opens_with_ctrl_comma`, `tests/test_file_explorer.py::test_the_palette_lists_device_files` |
| **ST-10** The command palette (Ctrl+K) runs any menu command, and opening or closing it changes nothing else: Stop, Refresh, presets and closing zLog work afterwards. | W | `tests/test_command_palette.py::test_the_palette_runs_a_menu_command`, `tests/test_command_palette.py::test_a_preset_saved_after_the_palette_is_listed_in_it`, `tests/test_main_window_ios.py::test_stop_works_after_the_palette`, `tests/test_main_window_ios.py::test_refresh_lists_an_iphone_after_the_palette`, `tests/test_main_window_ios.py::test_closing_zlog_after_the_palette_stops_an_iphone_in_a_background_tab` |

## Escapes

Every bug found after a release gets one line here, in the same change as its fix: "#NN (vX.Y.Z): should have been caught by <check>; added <test / map entry>".

- (v1.4.0): folding a stack trace with a line selected could crash zLog; should have been caught by a check that folding announces its layout change before making it; added VI-10 and `tests/test_log_model.py::test_folding_announces_the_layout_change_before_making_it`.
- (v1.4.0): a saved log or session with rows that have no thread ID (This PC, Launch App) reopened with the whole line in the message; should have been caught by a save-and-reopen check using a row from each source, not only rows with a thread ID; added `tests/test_session.py::test_row_without_thread_id_reopens_with_its_fields` and updated ST-04, ST-05 and PA-01.
- (v1.4.0): a native crash frame with only a build ID after the library was taken as already having a symbol, so loaded symbols never resolved it; should have been caught by a parser check using each suffix Android prints, not only the offset and symbol forms; added `tests/test_native_trace.py::test_resolving_a_frame_keeps_its_build_id` and updated VI-04.
- (v1.4.0): a native crash frame from a library with `+` or `@` in its name, such as `libc++_shared.so`, was looked up under a cut name; should have been caught by a parser check using real NDK library names, not only plain ones; added `tests/test_native_trace.py::test_a_library_name_is_read_whole` and `tests/test_native_trace.py::test_part_of_a_file_name_is_not_taken_for_the_library` and updated VI-04.
- (v1.4.0): a native crash frame with an offset and a symbol was given a second symbol; should have been caught by a parser check that combines the suffixes, not only one at a time; added `tests/test_native_trace.py::test_an_offset_frame_with_a_symbol_is_left_alone` and updated VI-04.
- (v1.4.0): a native crash frame whose symbol starts with `offset` had it replaced; should have been caught by a parser check using a symbol that looks like the placeholder; added `tests/test_native_trace.py::test_a_symbol_starting_with_offset_is_left_alone` and updated VI-04.
- (v1.4.0): opening the command palette stopped most menu commands in it from running and broke Stop, Refresh, saving a preset and closing zLog; should have been caught by a check that runs a command from the palette and then uses the window, not only one that lists its labels; added ST-10, `tests/test_command_palette.py` and `tests/test_main_window_ios.py::test_stop_works_after_the_palette`.

## Harness escapes

A process rule broken by a session gets one line here: what happened, and the guard case or permission rule that now stops it. A new `deny` or `ask` rule needs the maintainer's approval.

---

## Untested: backlog

- SO-05: live debug-output capture.
- SO-06: live Event Log subscription.
- SO-13: reading crash reports from a real phone.
- SO-14 and SO-15: browsing and copying with Device Files on a real phone. On one MIUI phone the listing command, a release app's refusal and an app's shared folder were checked by hand with `adb`, not in zLog. Reading an app's private files has never succeeded on a phone, because no debug build was available to try.
- SO-16: the real go-ios download, and the check against a real Apple device service.
- SO-17: streaming the log of a real iPhone.
- SO-18: a real iPhone's name, the row shown before Trust is tapped, and resuming after it is plugged back in.
- The built Windows executable: only the maintainer's release checklist.
