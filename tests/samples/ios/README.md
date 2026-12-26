# go-ios against a real iPhone

Recorded on 2026-12-26 for step 6 of `docs/plans/release-1.5.0.md`. The samples in this folder
keep the shape of go-ios output; names, ids and app identities are made up.

## Outcome

Logs, crash reports and files all worked with no tunnel and without admin rights, so steps 8
to 12 go ahead. D1 selects `ios ostrace`: it needs no tunnel, gives a level, and is the only one
of the two that gives fractions of a second. `syslog --parse` also loses every line of a message
after the first.

## Setup

| Item | Value |
|---|---|
| go-ios version | 1.3.2 (`ios version` prints `{"version":"1.3.2"}`), newest release on the day, published 2026-08-11 |
| Windows download | https://github.com/danielpaulus/go-ios/releases/download/v1.3.2/go-ios-win.zip |
| Zip SHA-256 | `939c6bcaafed183a92afb9f79cc11b1f935fa6389bfc94d3902e3f52c4dff3fe` (8824605 bytes) |
| Zip content | only `ios.exe` |
| Licence | MIT |
| iPhone | iPhone 15 (`iPhone15,4`) |
| iOS | 27.2.1 (24B156) |
| Windows | 10.0.26300, not run as administrator, no tunnel started |
| Apple installer | Apple Devices (Store app `AppleInc.AppleDevices` 1.1795.14600.0); no iTunes entry found |
| `127.0.0.1:27015` | accepted a connection |

## Output streams

- stdout held only results.
- stderr holds JSON log lines. Every command writes a `WARN` "go-ios agent is not running..."
  there, including the ones that succeed, so a line on stderr is not a failure.
- Errors go to stderr as `ERROR` lines with `msg` and often `err`, and the exit code is 1.
- With `--nojson` the stderr lines are `key=value` text.

## Commands

| Command | Result | Tunnel asked for | Errors on | Sample |
|---|---|---|---|---|
| `ios list --details` | worked | no | none seen | `list.txt` |
| `ios syslog --parse` | worked | no (`WARN` "failed to get tunnel info", then carries on) | stderr | `log.txt` |
| `ios ostrace` | worked | no (same `WARN`) | stderr | `log.txt` |
| `ios syslog --nojson` (extra sample) | worked | no (same `WARN`) | none seen | `log.txt` |
| `ios crash ls` | worked | no | none seen | `crash_list.txt` |
| `ios crash cp <pattern> <folder>` | worked | no | none seen | `report.ips` |
| `ios apps` | worked | no | none seen | `apps.txt` |
| `ios apps --filesharing` | worked | no | none seen | `apps.txt` |
| `ios fsync --app=<id> tree`, `pull` (app that shares files) | worked | no | none seen | `files.txt` |
| `ios fsync --app=<id> tree` (app that does not share files) | failed, exit 1 | no | stderr | `files.txt` |
| `ios file ls --app=<id>` (a separate command family) | failed, exit 1 | yes: "file command requires iOS 17+ with tunnel" | stderr | `files.txt` |

## Trust

The phone already trusted the PC, so the untrusted state was **not observed**. The output of
`ios list --details` before and after that point was identical.

## Logs

| | `ios ostrace` | `ios syslog --parse` | `ios syslog --nojson` |
|---|---|---|---|
| Line format | one JSON object | one JSON object | `Mon DD HH:MM:SS <device> name[pid] <Level>: message` |
| Level | `level` number and `levelName` | `level` name | name in `<>` |
| Levels seen | 0 Default, 1 Info, 2 Debug, 16 Error, 17 Fault | Notice, Error, Fault | Notice, Error |
| Process name | no field; `filename` is the executable path | `process`, may be `name(library)` or `name()` | `name`, `name(library)` or `name()` |
| Pid | `pid`, a number (0 is the kernel) | `pid`, a string | yes |
| Subsystem | `label.subsystem` and `label.category` on about 92% of lines | no | no |
| Fractions of a second | microseconds, with offset | no, whole seconds with no offset | no |
| Multi-line message | newlines escaped inside the JSON | only the first line is kept; the rest is silently lost | continues on lines with no prefix |
| Rate seen | about 3200 lines/s, about 1.4 MB/s | about 670 lines/s | not measured |

`ostrace` output is JSON by default. Its other keys are `threadId`, `imageName`, `imageOffset`
and `message`; `imageOffset` and `threadId` are numbers. `syslog --parse` keys are `timestamp`,
`device` (the phone's name), `process`, `pid`, `level` and `message`. The library in `process` is
often empty (`kernel()`).

No `syslog --parse` message in the capture held a newline, and many end on an open bracket. In
the v1.3.2 source, `Parser()` in `ios/syslog/syslog.go` matches the message with `.+`, which
stops at a newline.

### Unplugging

Neither command hangs or reconnects. Both exit with code 1, and nothing more arrives after the
phone is plugged back in.

| Command | `msg` | `err` |
|---|---|---|
| `ios syslog --parse` | `failed reading syslog` | `EOF` |
| `ios ostrace` | `failed reading os_trace entry` | `ostrace: failed to read magic byte: EOF` |

## Crash reports

- `ios crash ls` prints `{"files":[...],"length":n}`; the phone had 253 entries.
- Most names end `.ips.synced`, `.ips.ca.synced` or `.plist.synced`. `log-power-*.session`
  files are listed too. Many entries are under `Retired/`.
- `ios crash cp` takes a pattern matched against the base name. The full name copied one file.
  A name cut off after `.ips` copied nothing, with exit 0 and no message.
- The reports **stay on the phone**: the list after copying was byte for byte the same.
- A report is a one-line JSON header followed by a JSON body. In `report.ips` the threads,
  their frames and the used images are shortened.

## Apps

- `ios apps` prints a JSON array of `Info.plist`-like objects. All 118 entries were user apps
  with `ApplicationType` `User` and `SignerIdentity` `Apple iPhone OS Application Signing`.
- `UIFileSharingEnabled` was present, and `true`, on 21 of them and absent on the rest.
- `ios apps --filesharing` prints plain text lines `bundleid name version`. The name can contain
  spaces. It listed 22 apps: the 21 above and `com.apple.Fitness`, which `ios apps` did not list.
- `apps.txt` is trimmed to a few made-up entries and to the keys a parser needs.
- No app installed from Xcode was on the phone, so how one is told apart was **not observed**.
  Store apps carry the `SignerIdentity` above; a developer-signed app is expected, but not
  confirmed, to carry a different one.

## Files

- No `fsync` command lists one folder. `tree --path=X` walks everything under `X`.
- For an App Store app with file sharing, house_arrest `VendContainer` is denied
  (`InstallationLookupFailed`, an `INFO` line on stderr) and go-ios falls back to
  `VendDocuments`. `tree --path=.` then prints nothing and exits 0; `tree --path=Documents`
  lists the files.
- `pull` of one file worked: 16384 bytes, written into the destination folder.
- For an app without file sharing both calls are denied and the command exits 1. Its message
  says full access needs a developer profile and documents access needs
  `UIFileSharingEnabled`.
- Read from the v1.3.2 source and **not confirmed** by a run (the folder held one file):
  `tree` prints base names only, with folders ending in `/`, and on Windows it splits paths on
  `\` while the paths use `/`. The output would then be flat, with no indentation and no way to
  tell which folder a nested file is in. Step 12 has to check this first.
