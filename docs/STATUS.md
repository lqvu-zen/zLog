# zLog: project status

Kept by the project manager (`/devflow:manage-project`). **This file is the master.** Coding sessions **read** it but don't edit it: plan progress goes in each plan's own Status. Last updated 2026-12-31 09:45 (UTC+7).

## Roles

- **Vu Le-Quang (maintainer):** decides, merges, picks version numbers, runs the manual checks, reviews the behaviour map.
- **Coding sessions:** Claude Code running `/devflow:add-feature` and `/devflow:fix-bug` with the `devflow:*` agents (locator, designer, implementer, reviewer).
- **Project manager:** `/devflow:manage-project`. Keeps this file, the decision log and the open items; writes plan steps when the maintainer decides something. Never writes code; commits only its own doc files and never pushes.
- **Planner:** the `devflow:planner` agent.

## Working practices

- **Coding sessions:** one fresh conversation per plan step. Continue with `/devflow:next-step`.
- **The project manager:** run `/devflow:manage-project` at the start of a working day.
- **Prompts:** `docs/PROMPTS.md`.
- **Status and plan edits** may arrive uncommitted. Coding sessions commit them with their next change and never revert them.

## Releases: only two plans

| Release | What | Plan |
|---|---|---|
| 1.5.0, not scheduled | header refresh, Android crash reports and file explorer, iPhone support through go-ios; no release until the maintainer says the app is good enough | `docs/plans/release-1.5.0.md` |

## Where we are (2026-12-31)

- Latest release: v1.4.0 (2026-08-19). `main` carries unreleased features since: Docker, TCP and folder sources, Search All Tabs, bookmark notes in exports, webhook on watch hit, JSON auto-fields, and a webhook crash fix.
- Landed and pushed: `787f4d5` a TCP sender that reconnects right away is accepted; `5567f11` Qt state is cleaned up between tests, against the CI hangs and segfaults. Both plans are done and archived: `docs/archive/listener-reconnect.md`, `ci-test-isolation.md`.
- CI is green on `5567f11` (run 52789910935, second attempt; the first sat queued and was cancelled). Test jobs now take under 3 minutes each, down from up to 4.5 hours.
- 1.5.0 steps 1, 7 and 13 are done: header refresh (`280d07e`), saved rows with no thread ID (`d4395d9`), rejected second sender (`a3ea956`). CI is green on `a3ea956`.
- Plans and the plan archive are no longer tracked by git (`bfce600`); workflow actions moved to Node 24 (`03058ca`).
- 1.5.0 steps 3 and 14 are done: Android crash reports (`5aa444b`, not yet tried on a real phone), native frames with only a build ID (`d25c450`, CI green).
- Step 15 (three more native frame parser faults) added, next in the plan's Order.
- Step 13 left the other sources' error faults for a separate step, not yet planned.
- Landed and pushed: `b327ab6` Adopt devflow.
- 1.5.0 step 6 done (`704b34c`): go-ios works with a real iPhone. iPhone support is planned as steps 6 to 12 (`c676a79`); step 13 is the listener's rejected-sender fix.
- Done: the chrome refresh (`e16c5fb`, `68b7fcf`), now `docs/archive/ui-chrome-refresh.md`. A human still has to check it on Windows: the look, the Saved Filters width, double-click timing, a real Get adb… download, a live This PC capture.
- Deferred: `custom-log-format-preset.md`, `multi-line-entries.md`.
- 187 finished plans moved to `docs/archive/`. Links to their old paths remain in `CLAUDE.md`, `docs/ROADMAP.md`, one project skill and code comments.

## Vu Le-Quang to do

- Review `docs/BEHAVIOUR.md` and `docs/DESIGN.md`.

## Open GitHub issues (checked 2026-12-25 09:26)

| # | Title | Where it is |
|---|---|---|
| none | | |

## Parked and dropped

- **Parked:** `custom-log-format-preset.md` (needs sample lines), `multi-line-entries.md`.
- **Parked:** log formats for launched apps, with a built-in iOS syslog format; needs sample lines from an iPhone.
- **Dropped:** ETW tracing.

## Decision log

- 2026-12-31 09:45: **The three other native frame parser faults are fixed as one separate step, before 1.5.0** ("go as your recommendations"). `+` in library names, an offset frame that already has a symbol, a symbol starting with "offset". Added as step 15.
- 2026-12-31 08:50: **The BuildId parser fault is fixed as its own step, before 1.5.0.** Added as step 14, after step 3 and before step 4.
- 2026-12-31 08:47: **The Android crash reports design is approved as recommended.** Dropbox app crashes, native crashes, ANRs and tombstones plus the crash log, system apps included; a separate 760×520 window; no log tab; the screenshot driver may be edited.
- 2026-12-29 21:57: **The listener's reconnect fix is approved, and the rejected-sender problem is fixed separately, before 1.5.0** ("go as your recommendations"). Added as step 13; an unterminated last line from a sender stays dropped.
- 2026-12-26 21:30: **The open iPhone plan questions go by the project manager's picks** ("go as your recommendations"). Ship without crash reports or files if only that one fails the trial; list Xcode-installed apps; no merged view, `--tail`, Wi-Fi or symbolication; setup only from File → Set up iPhone…; fix the saved-log bug for missing thread IDs only; tag is the subsystem, else the process; Windows only; step 5 rewritten as the iPhone guide section.
- 2026-12-26 21:20: **iPhone support uses go-ios, downloaded on request, as Android uses `adb`.** Replaces the "no separate tool" line stamped 21:26 (that stamp and 21:22 ran ahead of the clock).
- 2026-12-26 21:16: **The file explorer starts from an app's folders, then `/sdcard` and a path box.** "Device Files…", app route built first; no upload, delete, rename, edit, preview, sync or root. Picked from the step 4 brainstorm.
- 2026-12-26 21:26: **zLog covers iPhone support itself, with no separate tool.** Replaces the go-ios choice of 21:22. Own code or a bundled Python library is still open; the iPhone steps are not in the plan yet.
- 2026-12-26 21:22: **The iPhone tool is go-ios.** libimobiledevice is a reference to learn from, not a second tool; whether to use a Python library as well is open.
- 2026-12-26 21:10: **iOS device support goes into 1.5.0.** iPhones in the device picker through go-ios: logs, crash reports, app files. Unparks iOS; replaces the 20:57 parking and the 21:06 guide-recipe line. Steps being planned.
- 2026-12-26 21:06: **iOS gets a guide recipe, not code.** Step 5 of 1.5.0: run a syslog tool through Launch App, Apple's tools for crash logs and files. iOS support stays parked.
- 2026-12-26 21:06: **The crash reports and file explorer dialogs have no `adb` built into them.** Cheap now, a rework later; does not unpark iOS.
- 2026-12-26 21:04: **Step 4 of 1.5.0 is a file explorer, not only copying.** Browse files and folders on the Android device, then download or copy them to the PC.
- 2026-12-26 21:01: **Android crash reports and app files go into 1.5.0.** Replaces the 21:00 line. Steps 3 and 4, each stopping at its design for approval; iOS stays parked.
- 2026-12-26 21:00: **Android crash reports and app files come later, outside 1.5.0.** Brainstorm them after the header refresh.
- 2026-12-26 20:59: **The next release is 1.5.0, planned in `release-1.5.0.md`.** Step 1 finishes the header refresh; the release step stays gated.
- 2026-12-26 20:57: **iOS support is parked; the header refresh is finished first.** Covers iOS logs, crash reports and app files.
- 2026-12-26 20:55: **Finished plans are archived.** Done, Abandoned and Superseded plans move to `docs/archive/`, indexed in its README; `docs/plans/` keeps open work only.
- 2026-12-25 09:48: **Header refresh questions settled as recommended.** Symbols in a header popover, a new `accent` theme token, Launch App… next to Start (the project manager's pick, the plan named none).
- 2026-12-25 09:46: **Both UI refresh plans approved, and they come first.** Replaces the 09:40 line that left the header refresh Draft; chrome is still built first, one at a time.
- 2026-12-25 09:42: **Chrome refresh questions settled as the plan recommends.** Saved Filters hidden until the first save, detail pane collapsed on first run, 6 px radius now.
- 2026-12-25 09:40: **Chrome refresh plan approved, to be built first.** The header refresh stays Draft; both edit the theme and layout files, so one at a time.
- 2026-12-25 09:30: **Adopted devflow.** It replaces zLog's own five skills; their facts moved into the profile.
