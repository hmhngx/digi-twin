# Pi application session: the four chosen applications (2026-11-09)

**Status: fixed before the sitting.** Nothing in this note is a result. No application-level data exists yet. The rules are in `notes/PI_APPS_SESSION_RULES_2026-11-08.md` and are not changed by this note; the steps are in `notes/PI_APPS_SESSION_RUNBOOK_2026-11-08.md`.

## What was chosen

The config is `pi/apps_config_2026-11-09.json`. It holds A1 to A4 and, unchanged from `pi/apps_config.example.json`, `burn4` (the schedule's `full_load` phase needs it, and the runbook says to keep it exactly as it is). The exact argv lists are in the config file, not repeated here.

| name | what it is | kind | mem_estimate_mib |
|---|---|---|---|
| A1 | `ffmpeg` encoding a generated test pattern (640x360, 30 fps, libx264, `veryfast`, one thread) to a null output | real program | 100 |
| A2 | `xz` level 6, one thread, compressing random bytes from `/dev/urandom` to `/dev/null` | real program | 120 |
| A3 | a Python script that allocates a 150 MiB bytearray, touches every 4096th byte once a second, and sleeps in between | scripted Python workload (memory holder) | 150 |
| A4 | a Python script that hashes a 64 KiB buffer with SHA-256 in an endless loop | scripted Python workload (hashing loop) | 20 |

A1 and A2 are real programs (`ffmpeg`, `xz`). A3 and A4 are short scripts run with `python3 -c`: workloads written for this session, not applications a user would run.

A2 is started as `sh -c "exec xz ..."` so that the shell can apply the redirections; `exec` makes `xz` replace the shell, so the process group has `xz` as its leader. The runbook (section 2.4, point 2) asks for a plain argv without a shell; the runner accepts this argv because it is a list and not a shell string (checked on the laptop, see below).

## What was tried on the Pi

Each of the four commands ran for 10 s on the Pi under `timeout` without error; the exit code was 124, which is `timeout` reporting that it stopped a command that was still running. This is the reported result of the trial. It was not repeated or checked when this note was written, and nothing done for this note touched the Pi. A 10 s trial does not show that an application keeps running for the 300 s of its phase.

Pi facts as reported with the trial: Raspberry Pi 3 B+ Rev 1.3, Debian 13, aarch64, Python 3.13.5, ffmpeg 7.1.5 with libx264, xz 5.8.1, 905 MiB RAM, `throttled=0x0` and 40.8 C at 20:24 local time.

## Memory estimates are guesses

The `mem_estimate_mib` values (100, 120, 150, 20) are guesses. They were not measured. The runner uses them for one thing only: before each app starts it checks that MemAvailable minus that app's estimate leaves at least 200 MiB (it does not add the estimates of apps already running). The real footprints of the applications come from the session data, by the definition in the rules note, section 4.

## Checks made on the laptop (not on the Pi)

- The file parses as JSON, has no placeholder text left, and `pi/run_apps.py` accepts all five apps (argv lists of strings, `mem_estimate_mib` numbers).
- `--print-plan` with this config and `pi/apps_schedule_2026-11-08.json` prints 15 phases, 5 apps used, total 3720 s, and no `PLACEHOLDERS` line. It starts nothing.
- `tests/test_run_apps.py`: 93 tests, all OK under WSL Linux; on Windows 93 run with 9 skipped (the tests that need Linux).
- Nothing in `pi/run_apps.py` has run on the Pi yet.

## Hash

SHA-256 of `pi/apps_config_2026-11-09.json` (LF line endings, 1602 bytes, no BOM; `Get-FileHash`, `sha256sum` and Python agree):

`8c87de7732c3b946390af58c29659d264d16f4dfc085e46d495252b1b3cb3509`

This is `<CONFIG_SHA256>` of the runbook. The config cannot change from this commit on. If a check on another checkout gives a different hash, line endings are the first thing to look at.
