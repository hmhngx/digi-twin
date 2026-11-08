# Pi application-level session: runbook (written 2026-11-08)

**Not run. No session data exists.** Written before the session, from the code and from earlier notes. `pi/run_apps.py` has been tested on a fake Pi and on a Linux machine (a WSL Ubuntu on the laptop) by `tests/test_run_apps.py`; it has **never run on the Raspberry Pi**. Every statement below about the Pi that has not been seen there is marked. The rules of the session are in `notes/PI_APPS_SESSION_RULES_2026-11-08.md`; this runbook changes none of them. Structure and many steps come from `notes/PI_THERMAL_SESSION_RUNBOOK_2026-10-31.md` (the "thermal runbook" below), which is not edited.

How to read it. Every command sits in its own block and is followed by a line that starts "What you should see". That line says one of: **Seen** (an earlier note recorded it on this Pi; the note is named), **Read from the code, not tested on the Pi** (taken from the repository's code, never run on the Pi in this form), **Not tested on this Pi** (a standard tool), or **UNVERIFIED** (a guess about this Pi). Anything else you see is a reason to stop and write it down (section 12), not to improvise.

Placeholders, never replaced inside a file of the repository: `<LAPTOP_IP>` the laptop's IPv4 address on the hotspot; `<PI_IP>` the Pi's IPv4 address on the hotspot; `<PI_USER>` the user name chosen in Raspberry Pi Imager; `<PI_HOST>` the name that resolved to the Pi in the bring-up runbook, used only to read the address once; `<TOKEN>` the token of this sitting, never written down; `<CONFIG_FILE>` the name of Monday's apps config (for example `pi/apps_config_2026-11-09.json`); `<CONFIG_SHA256>` its hash; `<time>` the time stamp in a file name.

## 0. Rules to keep

- Do not change the Ditto port-forwards to listen on all network interfaces or on any LAN address (Ditto still has its default login).
- The token is like a password: never in a file, a command line, a message or git. It travels over plain HTTP. Make a fresh one for this sitting and use it for nothing else. `pi/run_apps.py` removes `PI_SHARED_TOKEN` from the environment the apps inherit, but run it in a window where the token was never set.
- Never put a secret in the apps config. `env_extra` takes non-secret values only, and an argument that is secret goes in `secret_args` so the log shows `<REDACTED>`; better, an app that needs a secret is not used.
- Once the hashes have been checked, do not edit, rename or delete any file of section 3, on the laptop or on the Pi. If something is wrong, stop and write it down.
- Do not open, edit or save the copies of the logs after section 10. A program that offers to save is the danger; say no.
- No phase is re-run and no threshold is changed to get a result (rules, sections 6 and 10). An app that is skipped or exits early is reported and not repeated.
- The four application commands are chosen **once**, in section 2, and cannot change after the config's hash is written into the session record. Do not choose, change or drop an app because of a temperature.
- Stop and remove the firewall rule when you finish (section 11).
- Do not touch `.git`, the cluster, `minikube` or `helm` during the sitting except the commit of section 2.

## 1. What you need

- The laptop (Windows), plugged in, with Windows sleep and the screen timeout set to "never" for the sitting (restore them in section 11). The run is about 62 minutes, the whole sitting about 2.5 hours; if the laptop sleeps, the receiver stops and readings are lost for good (section 9). Whether your phone's hotspot stays up with the screen locked is **not verified**: keep the phone awake and plugged in too.
- The Raspberry Pi 3 B+ with its power supply and the phone as the hotspot (it must give the Pi internet access, for the clock; **not verified** for your phone).
- The Ditto stack and port-forwards running, because the receiver is started live (section 8, step 2).
- A stopwatch (the phone).
- Laptop windows: **W1** PowerShell for the receiver (the token lives here); **W2** PowerShell as Administrator, for the firewall rule only; **W3** PowerShell for copying and hashing. Do not click inside W1 while the receiver runs: a click starts text selection, which pauses the program until you press Esc.
- Pi windows, all ordinary `ssh` windows (the Pi has no tmux): **S** the sender; **R** the app runner; **L** a window used only to look and to run the checks (open it first; the others later).
- Windows 11 includes `ssh` and `scp`.

## 2. Monday morning, before the sitting: choose and fix the four applications

Nothing in this section starts a load. It only looks, then fixes four commands.

**2.1 Look at the Pi (window L, read-only).** One block, each line a standard command.

```bash
uname -m; head -3 /etc/os-release; free -m; df -h /; vcgencmd measure_temp; vcgencmd get_throttled
python3 --version
which setsid
```

What you should see: the architecture (`armv7l` or `aarch64` on a Pi 3 B+; **UNVERIFIED** which one this install is), the first three lines of the OS release, memory in MiB, free space on `/`, `temp=<n>'C`, `throttled=0x0`. Seen: `throttled=0x0` and the temperature file as sources in the thermal runbook, section 5.3; the rest is Not tested on this Pi. Write all of it down. Under-voltage bits (`0x1`, `0x10000`) or a nearly full disk are reasons to stop and fix first.

Added with the amendment of 2026-11-08: `python3 --version` prints the Python version (the files are written for Python 3.7 and later; **[UNVERIFIED on this Pi]** which version this install has), and `which setsid` prints a path if `setsid` exists and nothing if not (only the optional test 7.5 needs it; **[UNVERIFIED on this Pi]**).

**2.2 Which candidate programs exist.** A `which` for each program you would like to use; it prints a path for each one that exists and nothing for the others.

```bash
which python3 curl wget sqlite3 gzip xz ffmpeg chromium chromium-browser firefox grafana-server stress-ng sha256sum openssl
```

What you should see: a path per installed program, nothing for the rest. Not tested on this Pi. Nothing is installed for this session: choose from what is already there.

**2.3 Candidate ideas.** Ten ideas, none of them known to be installed or to run on this Pi. The right-hand column says what the idea is meant to exercise, as a hope and not a measurement.

| # | Idea | Meant to exercise | Status |
|---|---|---|---|
| 1 | A browser loading a local page in a loop (a headless browser, if one is installed) | CPU, memory, many processes | [UNVERIFIED on this Pi] |
| 2 | A Grafana server (if a binary for this Pi's architecture exists) | CPU in bursts, memory | [UNVERIFIED on this Pi] |
| 3 | A simple HTTP server on the loopback interface plus a request loop (one small wrapper script) | CPU, a little memory | [UNVERIFIED on this Pi] |
| 4 | File compression in a loop (`gzip` or `xz` of a generated file) | CPU, some disk | [UNVERIFIED on this Pi] |
| 5 | A database insert loop (`sqlite3` from Python, into a file under `/tmp`) | CPU, disk writes | [UNVERIFIED on this Pi] |
| 6 | A numeric script (a long loop of arithmetic or a small matrix product, pure Python) | CPU, one core | [UNVERIFIED on this Pi] |
| 7 | A memory-holding script (allocate and touch N MiB, then sleep) | memory, almost no CPU | [UNVERIFIED on this Pi] |
| 8 | A media transcode (`ffmpeg` of a generated test pattern to a null output) | CPU, all cores, memory | [UNVERIFIED on this Pi] |
| 9 | A checksum loop (`sha256sum` or `openssl speed` on a file or a pipe) | CPU, one core | [UNVERIFIED on this Pi] |
| 10 | A text-processing loop (sort and count a generated file, or JSON encode and decode, in Python) | CPU, memory | [UNVERIFIED on this Pi] |

**2.4 What an application must be.** (1) It keeps running for at least 300 s without help: a loop or a server, not a job that finishes (an app that exits early gets no footprint and is not repeated). (2) It starts from one argv list (no shell, no pipes; anything more is a small wrapper script that you write, copy to the Pi and hash like any other file, and that is part of the app). (3) It needs no display, no root, no network beyond the loopback, and no secret. (4) It stops on SIGTERM. (5) It does not write large files (check the free space from 2.1). (6) It stays under the memory reserve: `mem_estimate_mib` in the config is a guess you may set per app so that the runner's check is meaningful. Choose by availability and by running time only.

**2.5 Write the config (laptop, repo folder).** Copy `pi/apps_config.example.json` to `<CONFIG_FILE>` and replace the four placeholders `<COMMAND_FOR_A1>` to `<COMMAND_FOR_A4>` by argv lists, e.g. `{"argv": ["python3", "/path/to/script.py"]}` (optional keys: `cwd`, `env_extra`, `secret_args`, `mem_estimate_mib`). **Keep the `burn4` entry exactly as it is.** Then check it with the runner's own parser; this starts nothing and writes nothing:

```powershell
venv\Scripts\python.exe pi\run_apps.py --apps <CONFIG_FILE> --schedule pi\apps_schedule_2026-11-08.json --print-plan
```

What you should see: `run_apps plan: 15 phases, 5 apps used`, the five apps with their argv lists, 15 phase lines, `total 3720 s (62.0 min)`, `now: MemAvailable unavailable here; temperature unavailable here` (it is the laptop), and **no** `PLACEHOLDERS in:` line. A `PLACEHOLDERS` line means a placeholder is still there; an `ERROR` line means the file is wrong. Read from the code and run on the laptop on the example files (with the placeholders: it printed `PLACEHOLDERS in: A1, A2, A3, A4` and exited 0); not tested on the Pi.

**2.6 Commit the config, then hash it.** Commit `<CONFIG_FILE>` (and any wrapper script it uses) with explicit paths, a plain subject line and no trailer, then:

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath <CONFIG_FILE>).Hash.ToLower()
```

What you should see: 64 hex digits. This is `<CONFIG_SHA256>`. **Write it into the session record now, before anything starts.** It is the hash of the bytes in the working copy; if a later check on another checkout differs, line endings are the first suspect. The runner logs the hash of the file it reads, and the analysis compares the two (rules, section 7). Not tested on this Pi.

## 3. The files and their hashes

Computed on 2026-11-08 on the laptop with SHA-256. The first five rows are copied to the Pi, with Monday's config and its wrapper scripts; the example config is only checked on the laptop; the rules note stays on the laptop and is listed because a file cannot contain its own hash. A file whose hash differs is the wrong version: do not use it.

| file | SHA-256 | what it is |
|---|---|---|
| `pi/run_apps.py` | `52251e4d00bb87e292145d9450a74a452226360c5fcaa962249072a28b877000` | the app runner (commit 04beb4a) |
| `pi/apps_schedule_2026-11-08.json` | `12981b5373082638aced7cc3589f21436371747f235ef973e6fd6e6dd06901b0` | the real schedule, 15 phases, 3720 s |
| `pi/pi_sender.py` | `7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee` | the sender, unchanged since run 1 |
| `twin/__init__.py` | `813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67` | the sender imports `twin` |
| `twin/pi_protocol.py` | `3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c` | the sender imports it |
| `pi/apps_config.example.json` | `28c4a6694c0270e0d98f8e867e4f869a08c0bf498236a0a44ea3a05950622823` | the example with placeholders; copied for reference only, never run |
| `<CONFIG_FILE>` | `<CONFIG_SHA256>` | Monday's real config, committed and hashed in section 2 |
| `notes/PI_APPS_SESSION_RULES_2026-11-08.md` | not listed | the rules; laptop only |

**Check on the laptop (W3, from the repo folder).** Prints one line per file.

```powershell
$sums = @'
52251e4d00bb87e292145d9450a74a452226360c5fcaa962249072a28b877000  pi/run_apps.py
12981b5373082638aced7cc3589f21436371747f235ef973e6fd6e6dd06901b0  pi/apps_schedule_2026-11-08.json
7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee  pi/pi_sender.py
813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67  twin/__init__.py
3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c  twin/pi_protocol.py
28c4a6694c0270e0d98f8e867e4f869a08c0bf498236a0a44ea3a05950622823  pi/apps_config.example.json
'@
foreach ($line in ($sums -split "`r?`n")) {
  if (-not $line.Trim()) { continue }
  $want, $path = $line -split '  ', 2
  $got = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLower()
  '{0}  {1}' -f $(if ($got -eq $want) { 'OK  ' } else { 'FAIL' }), $path
}
```

What you should see: six lines, each starting `OK`. Not tested on this Pi (the laptop side; the same block pattern was used in the thermal runbook, section 2). Any `FAIL` means the file on the laptop is not the one this runbook was written for: stop. Then check `<CONFIG_FILE>` the same way against `<CONFIG_SHA256>`.

## 4. One network, the firewall rule, the token

**4.1 One network only: the phone hotspot.** Turn on the hotspot. Connect the laptop's Wi-Fi to it. Unplug any Ethernet cable and turn any VPN off. Power on the Pi and wait about a minute.

```powershell
ipconfig
```

What you should see: one adapter, the laptop's Wi-Fi, with an `IPv4 Address`; note it as `<LAPTOP_IP>` (it can change whenever you reconnect, so read it again each sitting). Every other adapter says `Media disconnected`, or is not listed. Not tested on this Pi.

```powershell
ping -4 <PI_HOST>
```

What you should see: replies, with the address of the Pi; note the IPv4 address as `<PI_IP>`. This is the only use of the name: **every `ssh` and `scp` command below uses `<PI_IP>`**, because a `.local` name may stop resolving in the middle of a sitting. If the name does not resolve, read the Pi's address from the phone's list of hotspot devices (**UNVERIFIED** that your phone shows one). As in the bring-up runbook, section 2; not re-tested here. Some phone hotspots stop devices from talking to each other ("client isolation"); that is **not verified** for your phone, and it is the first suspect if the sender cannot reach the receiver (section 12).

**4.2 The firewall rule (W2, Administrator).** The rule has the name used in the thermal runbook, so its clean-up command works unchanged. First look at what exists.

```powershell
Get-NetFirewallRule -DisplayName "pi-*" | Format-Table DisplayName, Enabled, Direction, Action
```

What you should see: nothing, or the rule `pi-thermal-session` of an earlier sitting. A leftover rule was meant to be removed at the end of that sitting and may carry an old `<PI_IP>`: remove it with the command of section 11 before you go on. Not tested on this Pi.

```powershell
New-NetFirewallRule -DisplayName "pi-thermal-session" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -RemoteAddress <PI_IP> -Profile Any
```

What you should see: a block of properties for the new rule, with `Enabled : True` and `RemoteAddress : <PI_IP>`. Only the Pi's address can reach port 8765. If the Pi or the laptop reconnects and gets a new address, remove the rule and make it again (section 12). Not tested on this Pi.

**4.3 The token of this sitting (W1, repo folder).**

```powershell
venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

What you should see: one line of 43 characters (letters, digits, `-`, `_`). Copy it. This is `<TOKEN>`. Not tested on this Pi.

```powershell
$env:PI_SHARED_TOKEN = Read-Host "Paste the token"
```

What you should see: the prompt `Paste the token:`; paste `<TOKEN>` and press Enter; nothing is echoed back. The variable exists only in W1 (the receiver window), typed fresh and never stored. Not tested on this Pi.

## 5. Copy the files to the Pi, and check them there

**5.1 Check the hashes on the laptop first** (section 3, block in W3, and `<CONFIG_FILE>`). Only if all are `OK`:

```powershell
ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP> "mkdir -p ~/digi-twin/pi ~/digi-twin/twin"
```

What you should see: the first connection asks you to type `yes` to trust the Pi; then a password prompt or a key login; then the prompt returns with no output. Seen in the bring-up runbook, section 5 (there with the `.local` name). `-o ServerAliveInterval=15` makes the client send a keep-alive every 15 s; it helps a quiet connection survive a hotspot that drops idle connections and lets a dead connection be noticed, it does **not** make a run survive a drop (section 9.4). Use this option in every `ssh` window of the sitting. `-o ServerAliveCountMax=40` (added with the amendment of 2026-11-08) makes it 15 s x 40 = about 10 minutes of silence before the client gives up, where the default of 3 gives about 45 s; it does not help if the hotspot assigns the Pi or the laptop a new address.

```powershell
scp pi/run_apps.py pi/apps_schedule_2026-11-08.json <CONFIG_FILE> pi/pi_sender.py <PI_USER>@<PI_IP>:~/digi-twin/pi/
```

What you should see: four lines, one per file, each ending `100%`. Add any wrapper script of an app to this command, with its own destination if it is not under `pi/`. Not tested on this Pi. `scp` overwrites without asking: that is what you want here, because the hash check on the Pi decides what is there.

```powershell
scp twin/__init__.py twin/pi_protocol.py <PI_USER>@<PI_IP>:~/digi-twin/twin/
```

What you should see: two lines, each ending `100%`. Not tested on this Pi. Nothing else is copied: not the rules note, not a log, not `.git`, not an editor's file.

**5.2 Check the hashes on the Pi.** Open the look window **L**.

```powershell
ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP>
```

What you should see: the Pi's prompt. Seen in the bring-up runbook, section 6.

```bash
cd ~/digi-twin
set -o noclobber
cat > SHA256SUMS_apps.txt <<'EOF'
52251e4d00bb87e292145d9450a74a452226360c5fcaa962249072a28b877000  pi/run_apps.py
12981b5373082638aced7cc3589f21436371747f235ef973e6fd6e6dd06901b0  pi/apps_schedule_2026-11-08.json
7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee  pi/pi_sender.py
813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67  twin/__init__.py
3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c  twin/pi_protocol.py
<CONFIG_SHA256>  <CONFIG_FILE>
EOF
sha256sum -c SHA256SUMS_apps.txt
```

What you should see: six lines `<file>: OK` and no `FAILED` and no `WARNING`. **Before pasting, replace the last line with the real hash and path** (`<CONFIG_SHA256>` and `<CONFIG_FILE>` are placeholders); add one line per wrapper script. Not tested on this Pi (`sha256sum` is a standard tool; the thermal runbook used it the same way). `set -o noclobber` makes the shell refuse to overwrite a file with `>`; if `cat` says `cannot overwrite existing file`, the sums file is already there from an earlier try, which is fine, and you run only the last line. If anything is `FAILED`: do not start anything; copy that file again (5.1) and re-check.

## 6. Checks on the Pi (window L)

**6.1 One network on the Pi.**

```bash
ip -4 -br addr
```

What you should see: the loopback line and one Wi-Fi line with an IPv4 address (that is `<PI_IP>`). No second network interface with an address. Not tested on this Pi.

**6.2 The helper that reads the runner logs** (create it once; it only reads).

```bash
cat > check_apps_log.py <<'PY'
import json, sys

def load(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]

for path in sys.argv[1:]:
    ev = load(path)
    counts = {}
    for e in ev:
        counts[e["type"]] = counts.get(e["type"], 0) + 1
    print(path)
    print("  events: " + " ".join("%s=%d" % kv for kv in sorted(counts.items())))
    for e in ev:
        if e["type"] == "start":
            print("  start: total_s=%s n_cpus=%s max_temp_c=%s reserve_mib=%s temp_c_at_start=%s" % (
                e["total_s"], e["n_cpus"], e["max_temp_c"], e["reserve_mib"], e["temp_c_at_start"]))
            print("  apps_sha256=%s" % e["apps_sha256"])
            print("  schedule_sha256=%s" % e["schedule_sha256"])
        elif e["type"] == "phase_end":
            print("  %-16s %-11s wall_s=%.1f started=%s skipped=%s" % (
                e["name"], e["status"], e["wall_s"], ",".join(e["apps_started"]) or "-", ",".join(e["apps_skipped"]) or "-"))
        elif e["type"] == "app_stop" and e["stopped_by"] != "duration":
            print("  app_stop %s in %s: stopped_by=%s returncode=%s" % (e["name"], e["phase"], e["stopped_by"], e["returncode"]))
        elif e["type"] in ("app_skipped", "guard_stop", "warning"):
            print("  !! %s: %s" % (e["type"], {k: v for k, v in e.items() if k not in ("type", "t_epoch_ms", "t_mono_ns")}))
    ends = [e for e in ev if e["type"] == "end"]
    if ends:
        print("  end: %s, phases_completed=%s" % (ends[-1]["reason"], ends[-1]["phases_completed"]))
    else:
        print("  end: NO END RECORD (still running, or killed)")
PY
```

What you should see: the prompt returns with no output. The helper reads the field names documented in the module text of `pi/run_apps.py`; it was run when this runbook was written on a log that the runner wrote on a fake Pi, and never on a log from the real Pi. Use it as `python3 check_apps_log.py <log> [<log> ...]`.

**6.3 The state of the Pi.** Run this block with `TAG=before_rehearsal` now, `TAG=before_real` in section 8, and `TAG=after_real` in section 9. With `noclobber` on, a tag that already exists is refused; use a new tag (for example `before_real_2`), never delete.

```bash
TAG=before_rehearsal
{ date -u +%Y-%m-%dT%H:%M:%SZ
  vcgencmd get_throttled
  echo "temp_c $(python3 -c "print(int(open('/sys/class/thermal/thermal_zone0/temp').read()) / 1000)")"
  grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
  LC_ALL=C timedatectl | grep -i 'synchronized'
} > pi_state_$TAG.txt
cat pi_state_$TAG.txt
```

What you should see: six lines, in this order: the date (the Pi's clock in UTC); `throttled=0x0`; `temp_c 48.312` (the value will differ); `MemTotal:  <n> kB`; `MemAvailable:  <n> kB`; `System clock synchronized: yes`. Seen: the format, in the thermal runbook section 5.3 (the `throttled=0x0` format and the temperature file are recorded in the spec and in the run-1 notes; `timedatectl` as the sender saw it in `notes/PI_SESSION1_RESULTS_2026-10-27.md`). Not tested on this Pi: `vcgencmd` and `timedatectl` through `grep` as called here.

Judge it like this. **Throttled:** `0x0` is expected; a set under-voltage bit (`0x1` or `0x10000`) is a run problem: if you see one before the real session, stop, check the power supply and cable, reboot the Pi, and look again. Other bits are written down, not judged; the "has occurred" bits (`0x10000` and up) stay set until the Pi reboots. **Clock:** `System clock synchronized: yes` is **required** before the real session (the receiver log and the runner log share the Pi's clock; a clock step in the middle of the run distorts every time axis). If it says `no`, wait two or three minutes (the hotspot must give the Pi internet) and read it again; if it stays `no`, do not start. **Temperature:** write it down.

**6.4 Memory.** The runner skips an app when `MemAvailable` minus the app's `mem_estimate_mib` would leave less than 200 MiB. Read the value now.

```bash
python3 -c "import re; kib = int(re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read()).group(1)); print(kib, 'KiB =', round(kib / 1024, 1), 'MiB')"
```

What you should see: `<n> KiB = <n> MiB`. Seen: the lowest MemAvailable in run 1 was 714868 KiB (698.1 MiB; thermal rules section 3), so a Pi in the same state should show about 700 MiB or more; with four applications running together the margin is smaller, which is why the runner checks before each start. If a leftover process holds memory, list it with `ps -eo pid,rss,args --sort=-rss | head -n 8` and end only your own leftovers with `kill <pid>`.

**6.5 The plan of the real schedule, ON THE PI.** The laptop cannot do this check: it prints "unavailable here" for memory and temperature.

```bash
python3 pi/run_apps.py --apps <CONFIG_FILE> --schedule pi/apps_schedule_2026-11-08.json --print-plan
```

What you should see: `run_apps plan: 15 phases, 5 apps used`, the argv lists exactly as in the config, 15 numbered phase lines, `total 3720 s (62.0 min); hard cap 7200 s; guard stops everything at 80 C; memory reserve 200 MiB`, `now: MemAvailable <n> MiB; temperature <n> C` (real numbers, not "unavailable here"), and no `PLACEHOLDERS` line. The command exits 0 and starts nothing and writes nothing. Read from the code, not tested on the Pi; the format was printed on the laptop on the example files.

## 7. The rehearsal (about 15 minutes)

The rehearsal checks only that the runner starts two harmless programs, logs, stops them cleanly and ends, with a **lowered guard of 70 C**. It uses two programs that only sleep, **not** A1 to A4. **Its data are never used for any result.** The sender is NOT running during the rehearsal, so that no rehearsal reading enters the receiver log of the real session; the receiver is not started yet either.

**7.1 The rehearsal files** (created on the Pi; they are not part of the repository).

```bash
cat > apps_rehearsal.json <<'EOF'
{"apps": {"H1": {"argv": ["sleep", "600"]},
          "H2": {"argv": ["python3", "-c", "import time; time.sleep(600)"]}}}
EOF
cat > schedule_rehearsal.json <<'EOF'
{"phases": [{"name": "r_idle", "kind": "idle", "duration_s": 30, "apps": []},
            {"name": "r_one", "kind": "apps", "duration_s": 30, "apps": ["H1"]},
            {"name": "r_two", "kind": "apps", "duration_s": 45, "apps": ["H1", "H2"]},
            {"name": "r_rest", "kind": "idle", "duration_s": 15, "apps": []}]}
EOF
python3 pi/run_apps.py --apps apps_rehearsal.json --schedule schedule_rehearsal.json --print-plan --max-temp-c 70
```

What you should see: no output from the two `cat` lines (with `noclobber`, a file that exists is refused: see 6.3), then a plan of 4 phases, `total 120 s (2.0 min)` and `guard stops everything at 70 C`. Read from the code, not tested on the Pi.

**7.2 Run 1: to the end.** Start the stopwatch when you press Enter in window R (open it first: `ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP>`, then `cd ~/digi-twin`).

```bash
python3 pi/run_apps.py --apps apps_rehearsal.json --schedule schedule_rehearsal.json --out apps_rehearsal_1.jsonl --max-temp-c 70
```

What you should see (window R): nothing for about 120 s, then `run_apps finished: completed (log apps_rehearsal_1.jsonl)`, and the prompt. The runner prints nothing while it runs. Read from the code, not tested on the Pi. If it prints `REFUSED` (exit 3, no file) or `ERROR the output file exists` (exit 2), see section 12.

While it runs (between 65 s and 100 s on the stopwatch, when both sleepers run; in window L), look once at the processes:

```bash
ps -eo pid,sid,pgid,ni,args | grep -E "[s]leep 600|[s]leep\(600\)"
```

What you should see: two lines, the `sleep 600` and the `python3 -c` one, each with `SID` and `PGID` equal to its own `PID` (each app leads its own session and group). Read from the code, not tested on the Pi (the same property was seen on a Linux machine in the tests). Write down what you see; it is not a go/no-go item.

After the `finished` line:

```bash
echo $?; python3 check_apps_log.py apps_rehearsal_1.jsonl; pgrep -af "run_apps.py|sleep 600|sleep\(600\)"; echo "pgrep exit $?"
```

What you should see: `0`; then `events: app_start=3 app_stop=3 end=1 phase_end=4 phase_start=4 start=1` (in this order, sorted), `temp_c_at_start=<n>`, the 64-digit `apps_sha256` and `schedule_sha256`, four phases `completed` (`r_one` with `started=H1`, `r_two` with `started=H1,H2`), `end: completed, phases_completed=4`; then no process line and `pgrep exit 1`. A process line is a leftover: section 12. Read from the code, not tested on the Pi.

**7.3 Run 2: stopped with Ctrl+C.** This practises the stop of section 9. New `--out` name (a log is never overwritten).

```bash
python3 pi/run_apps.py --apps apps_rehearsal.json --schedule schedule_rehearsal.json --out apps_rehearsal_2.jsonl --max-temp-c 70
```

What you should see: nothing until you act. At about 70 s on the stopwatch (the `r_two` phase runs from 60 s to 105 s, so both sleepers are running), press Ctrl+C **once**. Within a second or so the window prints `run_apps finished: SIGINT (log apps_rehearsal_2.jsonl)` and the prompt returns. A second press does nothing useful. Read from the code, not tested on the Pi.

```bash
echo $?; python3 check_apps_log.py apps_rehearsal_2.jsonl; pgrep -af "run_apps.py|sleep 600|sleep\(600\)"; echo "pgrep exit $?"
```

What you should see: `1`; `end: SIGINT`, the interrupted phase `interrupted`, an `app_stop` line with `stopped_by=signal` for each app that was running, no `r_rest` phase; no process line and `pgrep exit 1`. Read from the code, not tested on the Pi.

**7.4 Optional run 3: the guard on purpose.** The guard has never fired on this Pi. This run makes it fire, with the real `burn4` and a limit 3 C above the current temperature. How fast the Pi heats under it is **UNVERIFIED** (in run 1 a 100% CPU hold rose about 9 C in its first 10 s: results note `notes/PI_FORMULA_RESULTS_2026-11-07.md`, section 12). It heats the Pi a little; the wait after the rehearsal covers that. Skip it if you prefer; it is not a go/no-go item.

```bash
cat > schedule_guard_test.json <<'EOF'
{"phases": [{"name": "g_burn", "kind": "apps", "duration_s": 60, "apps": ["burn4"]},
            {"name": "g_never", "kind": "idle", "duration_s": 10, "apps": []}]}
EOF
TEMP=$(python3 -c "print(int(open('/sys/class/thermal/thermal_zone0/temp').read()) / 1000)"); echo "temp now $TEMP"
python3 -c "print(round($TEMP + 3.0, 1))"
```

What you should see: `temp now <n>` and a number 3 C higher. Use that number as `<LIMIT>` in the next command. Not tested on this Pi.

```bash
python3 pi/run_apps.py --apps <CONFIG_FILE> --schedule schedule_guard_test.json --out apps_rehearsal_3.jsonl --max-temp-c <LIMIT>
```

What you should see: after a few seconds `run_apps finished: guard_stop (log apps_rehearsal_3.jsonl)` and exit code 1; the log has a `guard_stop` record with a `reading_c` at or above `<LIMIT>`, `app_stop` with `stopped_by=guard`, no `g_never` phase, `end: guard_stop`; `pgrep -af "run_apps.py|sched_setaffinity"` shows nothing. Read from the code, not tested on the Pi; if the temperature is too slow to rise, press Ctrl+C and skip.

**7.5 OPTIONAL: detached start test (about 10 minutes; not part of the go / no-go).** Added with the amendment of 2026-11-08. Purpose: find out whether the sender and the runner can be started so that they keep running when the `ssh` window is closed. Section 9.4 says that closing the window ends both; that is the plain method, and **it stays the method of the real session unless this test proves the other one** (rule at the end of this subsection). Every statement about the Pi in this subsection is **[UNVERIFIED on this Pi]**: `setsid` (util-linux) is expected to start a command in a new session without a controlling terminal, so the hang-up of a closed window should not reach it; nobody has tried it here.

Do it only after 7.1 to 7.3 passed. It uses the two sleepers of 7.1, a lowered guard, and a rehearsal receiver (section 8 step 2 with `--dry-run` added; its log is a rehearsal log and is never used for a result). The token is typed fresh in window S1 and is not written to any file. A longer schedule keeps the runner going while the window is closed:

```bash
cat > schedule_detach_test.json <<'EOF'
{"phases": [{"name": "d_idle", "kind": "idle", "duration_s": 30, "apps": []},
            {"name": "d_one", "kind": "apps", "duration_s": 180, "apps": ["H1"]}]}
EOF
```

What you should see: no output (with `noclobber`, an existing file is refused). **[UNVERIFIED on this Pi]**

In window S1 (`ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP>`):

```bash
cd ~/digi-twin
set -o noclobber
read -s -p "Paste the token: " PI_SHARED_TOKEN; export PI_SHARED_TOKEN; echo
setsid python3 pi/pi_sender.py --receiver http://<LAPTOP_IP>:8765 > sender_detach_stdout.log 2> sender_detach_stderr.log < /dev/null &
setsid python3 pi/run_apps.py --apps apps_rehearsal.json --schedule schedule_detach_test.json --out apps_detach_test.jsonl --max-temp-c 70 > runner_detach_stdout.log 2> runner_detach_stderr.log < /dev/null &
pgrep -af "pi_sender.py|run_apps.py"
```

What you should see: the prompt returns at once; `pgrep` lists the sender and the runner with their PIDs. **Write both PIDs down and do not use `$!`**: `setsid` may start the command in a child process and exit, so `$!` can be the PID of a `setsid` that is already gone. On the laptop (W1) a receiver line every 3 s. **[UNVERIFIED on this Pi]**

Now **close the `ssh` window with its close button** (not `exit`), wait 20 s, open a new `ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP>` window and run:

```bash
cd ~/digi-twin
pgrep -af "pi_sender.py|run_apps.py"; python3 check_apps_log.py apps_detach_test.jsonl
```

What you should see: the same two PIDs still listed; `end: NO END RECORD (still running, or killed)`; and in W1 the lines kept coming while the window was closed. **[UNVERIFIED on this Pi]**

Stop them cleanly, one at a time, with SIGTERM (while the schedule is still running, about 3.5 minutes in all):

```bash
kill -TERM <RUNNER_PID>
sleep 5; python3 check_apps_log.py apps_detach_test.jsonl; pgrep -af "sleep 600"
kill -TERM <SENDER_PID>
sleep 3; pgrep -af "pi_sender.py|run_apps.py|sleep 600"; echo "pgrep exit $?"
```

What you should see: for the runner, `end: SIGTERM` in its log, the sleeper stopped, no `sleep 600` line; for the sender, the lines in W1 stop; at the end no process line and `pgrep exit 1`. Two things to know, both **[UNVERIFIED on this Pi]**: (a) a shell may start background commands with SIGINT ignored, and a program that inherits "ignored" does not react to Ctrl+C or `kill -INT` (the runner installs its own SIGINT handler, the sender does not), so a detached process is stopped with SIGTERM and not with SIGINT; (b) the sender has no handler for SIGTERM, so it ends at once **without** its final lines (`ntp check (end)` in `sender_detach_stderr.log` and `done:` in the stdout log).

**Rule: adopt the detached start for the real session ONLY IF all five are true:** (1) after the window was closed and reopened, both PIDs were still listed; (2) W1 showed no gap of more than 9 s between receiver lines; (3) `kill -TERM` ended the runner with `end: SIGTERM` and its sleeper was gone; (4) `kill -TERM` ended the sender and the receiver lines stopped; (5) the last `pgrep` printed nothing. If any one is false or you are not sure, **keep the plain method of section 8** and write down what happened. If you adopt it, write the decision and the PIDs of this test into the session record first, and know the price: the real session's stop order of 9.1 changes to the runner first with `kill -TERM`, the 5 minutes of rest, then the sender with `kill -TERM`, and the sender's `ntp check (end)` line will not exist. Section 9.4 describes the plain method and is not changed.

**Go / no-go.** **Go** only if all of this is true. Otherwise **no-go**: write down what happened, change nothing on the Pi, and take the files and the screen text to the next session of work (the fix is made on the laptop, the files are hashed again, section 3 is redone).

| # | condition | where you read it |
|---|---|---|
| 1 | run 1 started, its log has `start` and `end`, `end: completed, phases_completed=4`, exit code 0 | `check_apps_log.py`, `echo $?` |
| 2 | the two sleepers were started as separate sessions and groups (SID = PGID = PID) | the `ps` line |
| 3 | no warning, no `app_skipped`, no `guard_stop` in run 1 | helper (`!!` lines) |
| 4 | run 2 ended with `SIGINT`, exit code 1, the apps stopped (`stopped_by=signal`) | helper, `echo $?` |
| 5 | after each run `pgrep` finds nothing | `pgrep` |
| 6 | `apps_sha256` in the log equals the hash of `apps_rehearsal.json` (`sha256sum`) | helper, `sha256sum` |
| 7 | you can do the stop (one Ctrl+C) without a second press and without hunting for the window | you |

After the rehearsal, wait before the real session so that the Pi cools (ten minutes, a runbook step and not a rule), then go to step 1 of section 8.

## 8. The real session

The real session is 3720 s (62.0 min). Its nominal timeline is the table of the rules note, section 3 (a test compares the schedule file with it). In short: 5 min idle baseline; four single-app phases of 5 min, each followed by a 2 min rest; then 2, 3 and 4 apps together for 5 min each; a 3 min rest; 6 min of `burn4` (full load); a final 5 min rest.

**Step 1. The state of the Pi.** In window L run 6.3 with `TAG=before_real`, and 6.4. Go only if the clock is synchronized, no under-voltage bit is set, and you have written down the temperature. Operational start criterion, carried over from the thermal runbook (a runbook step and not a scoring rule; it removes nothing from the analysis): start when `temp_c` is **52.0 C or lower**. If it is higher, re-read every 5 minutes for up to 20 minutes after the first read (run 6.3 again with a new tag each time: `before_real_2`, `before_real_3`; the last read is the one that counts) and start as soon as a read is 52.0 C or lower. If it is still higher after 20 minutes, start anyway and write the temperature down. The 52.0 C was chosen for run 1's idle numbers on one Pi; nothing says it is the right one here.

**Step 2. The receiver, live (W1, repo folder, token set in 4.3).** "Live" means no `--dry-run`: it needs the Ditto stack and port-forwards (bring-up runbook section 8, step 1). Use `--dry-run` only if Ditto cannot be reached when you are about to start the receiver: decide before this step and never during the session, and if you use it write "not live" in your notes. Start, stop or change nothing in the cluster beyond the documented bring-up.

```powershell
venv\Scripts\python.exe twin\pi_receiver.py --bind <LAPTOP_IP>
```

What you should see: `Listening on <LAPTOP_IP>:8765  thing=<namespace>:pi_0  live Ditto PATCH  run log: ...\notes\_pi_runs\receiver_<time>.jsonl`. Write down the run log's file name: it is the receiver log of the session. If Ditto is not reachable, the receiver prints `WARN Ditto PATCH failed` for each sample and keeps logging every sample. Seen in the bring-up runbook, section 5, for the first line.

**Step 3. The sender (window S).** Open an `ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP>` window S, then:

```bash
cd ~/digi-twin
set -o noclobber
```

What you should see: no output. Not tested on this Pi.

```bash
read -s -p "Paste the token: " PI_SHARED_TOKEN; export PI_SHARED_TOKEN; echo
```

What you should see: `Paste the token:`; paste `<TOKEN>`, press Enter; nothing is echoed; the prompt returns. A line of its own, because pasting several lines would feed the next line to `read`. The token exists only in this window; the runner window R never sets it. Seen in the bring-up runbook, section 6.

```bash
python3 pi/pi_sender.py --receiver http://<LAPTOP_IP>:8765 > sender_apps_stdout.log 2> sender_apps_stderr.log
```

What you should see in window S: nothing; the prompt does not return (the sender runs until Ctrl+C). On the laptop (W1), a line every 3 s: `seq=<n> applied ditto=ok features=<n>`, and `POST /v1/probe -> 200` lines at the start. Seen in the bring-up runbook, section 6, for the receiver lines; the redirections follow the thermal runbook. Keep this window open and untouched for the whole session: closing it, or losing the connection, stops the sender (section 9.4).

**Step 4. The sender's start clock check (window L).**

```bash
cat sender_apps_stderr.log
```

What you should see: exactly one line, `ntp check (start): adjtimex rc=0 status=0x2001 maxerror_us=<n> -> True; timedatectl -> True`, and no `WARN` line. Seen: that line in session 1 (`notes/PI_SESSION1_RESULTS_2026-10-27.md`). Go only if both verdicts are `True`. Wait at least 60 s after starting the sender before step 6.

**Step 5. Write the hashes into the session record, before the schedule starts.** In window L:

```bash
sha256sum <CONFIG_FILE> pi/apps_schedule_2026-11-08.json pi/run_apps.py
```

What you should see: three lines. The first must equal `<CONFIG_SHA256>` from 2.6; write all three into the session record now. Not tested on this Pi. **From here on the config cannot change.**

**Step 6. Start the runner (window R).** Open `ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP>`, then:

```bash
cd ~/digi-twin
set -o noclobber
python3 pi/run_apps.py --apps <CONFIG_FILE> --schedule pi/apps_schedule_2026-11-08.json --out apps_session.jsonl
```

What you should see (window R): nothing for the whole session; the command prints only when it ends (section 9). Start the stopwatch when you press Enter and write down the clock time. Do **not** pass `--max-temp-c` unless you decided to lower the guard before the sitting (then write the value down). Read from the code, not tested on the Pi. If it prints `REFUSED` (exit 3, no file) or `ERROR` (exit 2), see section 12.

**Step 7. Check the start, at once (window L).** In the first minute, while the runner is still in the idle baseline:

```bash
python3 check_apps_log.py apps_session.jsonl
```

What you should see: `events: phase_start=1 start=1`, `end: NO END RECORD (still running, or killed)`, `start: total_s=3720 ... max_temp_c=80.0 reserve_mib=200 temp_c_at_start=<n>`, and `apps_sha256` equal to `<CONFIG_SHA256>`. If the hash differs, the wrong config is running: press Ctrl+C once in window R and start again with a new `--out` name (`apps_session_2.jsonl`; keep and report the aborted log) only while nothing but the 300 s baseline has run (the first app starts at 5:00); after that there is no restart. This is a runbook procedure, not a rule: the rules note does not mention it and is unchanged; the analysis is then given the log name explicitly. Read from the code, not tested on the Pi.

**Step 8. While it runs (62 minutes).** Do nothing to the Pi. Watch W1: a line every 3 s. Keep the laptop awake; keep the phone on; do not click inside W1. Write down any disconnect, any pause of the receiver lines, the time and what you did. If the Pi reaches the guard limit the runner stops by itself (section 9.3). You may look at the log from window L with `python3 check_apps_log.py apps_session.jsonl` or `tail -n 3 apps_session.jsonl`; do not run anything heavy in window L.

## 9. The end, a stop, and what to do when something breaks

**9.1 Normal end.** About 62 minutes after step 6, window R prints `run_apps finished: completed (log apps_session.jsonl)`. Run `echo $?`: `0`. Then start the stopwatch and let the sender and the receiver run **5 more minutes** (carried over from the thermal runbook; the readings after the runner's `end` record are outside the scoring span). Then:

1. Window S: press Ctrl+C **once**, and wait until the prompt returns. The sender writes its end check after an interrupt and not after SIGTERM (thermal runbook section 8.1, `pi/pi_sender.py`), so use Ctrl+C and nothing else.
2. Window L: `cat sender_apps_stderr.log` and `tail -n 1 sender_apps_stdout.log`.
3. Laptop W1: press Ctrl+C once; the receiver prints `stopping`.
4. Window L: run 6.3 with `TAG=after_real`.
5. Window L: `python3 check_apps_log.py apps_session.jsonl; pgrep -af "run_apps.py"; echo "pgrep exit $?"`, and look for leftover applications by name (`pgrep -af` with the programs' names).

What you should see: in `sender_apps_stderr.log` two lines, `ntp check (start): ...` and `ntp check (end): adjtimex rc=0 status=0x2001 maxerror_us=<n> -> True; timedatectl -> True`, with no `WARN` line; the last line of the stdout log, `<HH:MM:SSZ> done: <n> sent ok, <m> failed` (copy it into your notes). The check script: `events: ... end=1 phase_end=15 phase_start=15 start=1`, `end: completed, phases_completed=15`, 15 `phase_end` lines (`completed`; `started=` listing the apps that ran, `skipped=` any that did not), `!!` lines for anything skipped. No process of the runner or of an application left. Seen: the sender's two clock lines and its `done:` line in the format of run 1 and session 1. Read from the code, not tested on the Pi: everything about the runner.

**9.2 You decide to stop early.** One Ctrl+C in window R, then wait for `run_apps finished: SIGINT`. Only then stop the sender and the receiver as in 9.1 (after the 5 minutes). A second Ctrl+C does nothing useful. The partial session is reported as it is; it is not restarted.

**9.3 The guard stops the run.** Window R prints `run_apps finished: guard_stop (log ...)` and the exit code is 1. The runner has already stopped every application and ended the schedule. Do this: (1) write down the clock time and the temperature; (2) leave the sender and the receiver running for 5 more minutes, because the fall in temperature is part of the record; (3) stop them as in 9.1; (4) do not restart anything and do not re-run a phase: the rules report a partial session as it is (rules, section 6); (5) leave the Pi powered, idle and unmoved until it has cooled; do not shut it down at once. All of this is read from the code, not tested; the guard has never fired on this Pi (unless the optional run 3 of section 7 was done).

**9.4 The SSH session drops.** **The thermal runbook has no method that makes a run survive a dropped session; it deliberately does not use `tmux` or `nohup`** (the Pi has no tmux, and `nohup` would not help because the stimulus handles SIGHUP itself). This runbook keeps that method: a dropped `ssh` window ends what runs in it, and the runner is built to end cleanly. Read from the code, not tested on the Pi:

- **Window R (the runner):** a dropped `ssh` window sends SIGHUP to the runner. It has a handler for it like `pi/stimulus.py`: it stops every application (SIGTERM to each group, 5 s of grace, then SIGKILL), writes `phase_end` (`interrupted`) and `end` with `reason` `SIGHUP`, and exits with code 1. The apps run in their own sessions and never get the hangup themselves. Reconnect with a new window only to look (`python3 check_apps_log.py apps_session.jsonl`, then `pgrep -af` for leftovers). **Do not restart the runner**; keep the sender and the receiver running 5 more minutes and stop them as in 9.1. The partial session is reported as it is.
- **Window S (the sender):** the sender has no signal handler, so SIGHUP ends it at once; it writes no `ntp check (end)` and no `done:` line. You see it on the laptop: the receiver lines stop. Decided earlier (thermal runbook 8.4): do not restart the sender (a restart makes a new session with its own sequence numbers and leaves a gap, and the rules do not say how that is scored). Press Ctrl+C once in window R, wait for its end record, and report an incomplete session.
- **If the runner itself is killed without a chance to clean up** (SIGKILL or a crash; a power cut to the Pi ends everything): the applications are in their own sessions and keep running. Look with `pgrep -af` by program name and end them with `kill <pid>` (SIGTERM); the guard is gone with the runner, so do this at once and check the temperature (`vcgencmd measure_temp`). `burn4` also ends by itself after 420 s.
- `-o ServerAliveInterval=15` keeps a quiet connection alive through a hotspot that drops idle connections; it does not make a drop survivable.

**9.5 The laptop sleeps.** The receiver stops accepting, and the sender prints a `send failed` warning for each sample into `sender_apps_stderr.log` and keeps measuring; it does not queue the missed samples, so those readings are lost (thermal runbook 8.5). The runner does not depend on the laptop and goes on. Wake the laptop (press a key; do not click in W1). Check that the `seq=<n> applied` lines resume. If they do, write down the start and end times of the gap; nothing is restarted. If they do not resume, the hotspot probably gave the laptop or the Pi a new address: see section 12; a new sender target needs a sender restart, so treat it as the sender-window case of 9.4.

## 10. Copy the logs back

Do this only when everything has stopped (section 9). In window L first, the hash of each file on the Pi:

```bash
sha256sum apps_session.jsonl sender_apps_stdout.log sender_apps_stderr.log pi_state_before_real.txt pi_state_after_real.txt apps_rehearsal_1.jsonl apps_rehearsal_2.jsonl pi_state_before_rehearsal.txt apps_rehearsal.json schedule_rehearsal.json
```

What you should see: ten lines `<64 hex digits>  <file name>`. Copy them (select, copy). If you ran the optional run 3 add `apps_rehearsal_3.jsonl` and `schedule_guard_test.json`; if you restarted in step 7 add the `_2` logs (the aborted first-attempt log is copied and kept, is reported, and is never given to the scorer); if you re-read the temperature in step 1 add the extra `pi_state_before_real_<n>.txt` files. Not tested on this Pi.

On the laptop (W3, repo folder), check that no target name exists, then copy:

```powershell
$names = 'apps_session.jsonl','sender_apps_stdout.log','sender_apps_stderr.log','pi_state_before_real.txt','pi_state_after_real.txt','apps_rehearsal_1.jsonl','apps_rehearsal_2.jsonl','pi_state_before_rehearsal.txt','apps_rehearsal.json','schedule_rehearsal.json'
foreach ($n in $names) { if (Test-Path "notes\_pi_runs\${n}") { "EXISTS, do not copy over: $n" } }
```

What you should see: nothing printed. A line `EXISTS` means a name is taken: stop and ask; `scp` would overwrite it silently. Not tested on this Pi.

```powershell
foreach ($n in $names) { scp "<PI_USER>@<PI_IP>:~/digi-twin/${n}" "notes\_pi_runs\${n}" }
```

What you should see: ten `100%` lines. The receiver log of the session is already in `notes\_pi_runs\` (the name you wrote down in step 2). The files named `rehearsal` are kept only as evidence of the go decision; they are never analysed. Not tested on this Pi.

Check the copies against the Pi's hashes. Paste the lines you copied into the here-string between the markers, replacing the placeholder line:

```powershell
$sums = @'
<paste the sha256sum lines from the Pi here, one per file>
'@
foreach ($line in ($sums -split "`r?`n")) {
  if (-not $line.Trim() -or $line.StartsWith('<')) { continue }
  $want, $path = $line -split '\s+', 2
  $got = (Get-FileHash -Algorithm SHA256 -LiteralPath ("notes\_pi_runs\" + $path)).Hash.ToLower()
  '{0}  {1}' -f $(if ($got -eq $want) { 'OK  ' } else { 'FAIL' }), $path
}
```

What you should see: ten lines starting `OK`. A `FAIL` means a copy differs from the original: copy that file again into a new name. Not tested on this Pi.

Last, mark the copies read-only and then leave them alone:

```powershell
foreach ($n in $names) { Set-ItemProperty -LiteralPath "notes\_pi_runs\${n}" -Name IsReadOnly -Value $true }
```

What you should see: nothing printed. **Do not open, edit or save the copies in any program** (an editor or a viewer that re-saves changes the bytes and the hash); the analysis reads them. Also leave the receiver log of the session alone. Write the hashes of the real session's files in your notes. This is the copy-back method of the thermal runbook, section 9, unchanged. Not tested on this Pi.

## 11. Shutdown and clean-up

1. Window L: `sudo shutdown now`, then wait until the Pi's green light has stopped flickering before pulling the power (as in the bring-up runbook, section 9).

```bash
sudo shutdown now
```

What you should see: the `ssh` windows end with a closed-connection message, and later the Pi's green LED stops flickering. Seen in the bring-up runbook (section 9); not tested with this runbook.

2. Window S: the sender has ended (9.1); close all four `ssh` windows. Closing them also drops `PI_SHARED_TOKEN` on the Pi.
3. Laptop W2 (Administrator): remove the firewall rule and check that it is gone.

```powershell
Remove-NetFirewallRule -DisplayName "pi-thermal-session"; Get-NetFirewallRule -DisplayName "pi-*"
```

What you should see: no output from the second command (no `pi-` rule left). If a rule of an earlier sitting is listed, remove it too with its name. Not tested on this Pi.

4. Laptop W1: the token is cleared, and the screen and clipboard with it.

```powershell
Remove-Item Env:PI_SHARED_TOKEN; Clear-Host
```

What you should see: a clear window and no error. Then copy any other text over the clipboard (the token went through it) and close W1, W2 and W3. Not tested on this Pi.

5. Turn the hotspot off. Put the laptop's sleep and screen settings back.

## 12. If it goes wrong

| You see | Likely cause (all read from the code, not tested on the Pi, unless said) | What to do |
|---|---|---|
| `FAIL` or `FAILED` in a hash check | a file differs from the one this runbook was written for, or a copy was cut short, or line endings differ on another checkout | do not start; copy the file again (5.1) and re-check; if it stays, stop and write it down |
| `ERROR ... still contain a placeholder`, exit 2 | an `<COMMAND_FOR_A1>`-style placeholder is still in the config | fix the config on the laptop, commit, hash, copy again (section 2); this is a refusal, nothing ran |
| `ERROR unknown app name` or `lists the same app twice`, exit 2 | the config or schedule is wrong | do not edit on the Pi; fix on the laptop and start section 2 again |
| `REFUSED the SoC temperature cannot be read ...`, exit 3, no log file | the thermal file cannot be read, so the guard cannot work | do not start; the runner has no switch to run without the guard |
| `REFUSED the SoC temperature is ... C, at or above the limit`, exit 3 | the Pi is too hot to start with the chosen limit | wait for it to cool (6.3); do not raise anything |
| `ERROR the output file exists and will not be overwritten`, exit 2 | an `--out` name was used before | use the next number in the name; never delete the old log |
| `app_skipped` with `low_memory` in the log | MemAvailable was too low when that app was about to start | the phase went on without it; it is reported and not repeated; write it down |
| `app_skipped` with `spawn_failed` | the program could not be started (wrong path, no permission) | reported and not repeated; fix is for the next sitting, not this one |
| an `app_stop` with `exited_early` | the application ended by itself | reported, no footprint for it, not restarted |
| `run_apps finished: guard_stop` | the Pi reached the guard limit | section 9.3 |
| `pgrep` shows a process after a stop | an application or a runner is still there (a program that left its process group is not reached by the runner) | wait 5 s and look again; then `kill <pid>`; in the rehearsal only, `sudo reboot` is allowed; in the real session ask |
| sender: `send failed ... TimeoutError` or `ConnectionRefusedError`; nothing in W1 | wrong `<LAPTOP_IP>`, the firewall rule missing or made for another `<PI_IP>`, the receiver not running, the laptop asleep, or hotspot client isolation | in the real session see 9.5; before it, fix the cause and start again from section 8, step 3 |
| sender: `the receiver rejected the token (HTTP 401)` | the two tokens differ | redo 4.3 and the `read -s` step with the same text; before the real session only |
| receiver says `WARN Ditto PATCH failed` for every sample | the Ditto stack or port-forwards are not running | the samples are still logged; write it down; do not touch the cluster |
| the runner window or `ssh` dropped | SIGHUP ends the runner (cleanly) and the sender (at once) | section 9.4 |
| `ntp check (start)` shows `False` or `None` | the clock is not synchronized, or `adjtimex` is unreadable | do not start the runner; wait, re-check 6.3; if it stays, no-go |
| the receiver window stops printing | the laptop slept, the hotspot dropped, or a click paused the window (Esc resumes it) | wake the laptop, press Esc once in W1, check the lines resume; write down the gap |
| `throttled` shows `0x1` or `0x10000` | under-voltage was detected (power supply or cable) | a run problem; before the session fix it and reboot; during the session write it down |
| the Pi cannot be reached by `ssh` at all | it lost the hotspot or hung | do not power-cycle during a run; write down the time; the runner and the sender keep going on their own if the Pi is up |

## 13. What to write down with the session

The conditions change the meaning of the numbers: network = phone hotspot; date and local time of the runner's Enter; the stopwatch time; `<time>` of the receiver log; the temperature and `throttled` before and after (the state files), and the temperature at the start with any re-reads of step 1 (and "started anyway" if it was still above 52.0 C); whether the receiver was live or run with `--dry-run` (write "not live" in that case); the four application commands and the `<CONFIG_SHA256>` written before the start, and the hashes of the schedule file and the runner; whether the guard was lowered (and to what); whether the restart of step 7 was used; the room (door, window, fan, where the Pi lies, the case if any); the `done:` line of the sender; every disconnect, pause, warning, skipped app and action with its time; the SHA-256 of every copied file; anything you had to change to make a step work. The rules note decides what is counted; this list only keeps the facts the files cannot hold.
