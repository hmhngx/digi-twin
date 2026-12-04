# Blind Pi session: runbook for the sitting of Sunday 2026-12-06 (written 2026-12-04)

**Not run. No data of this session exists.** Written before the sitting, from the code and from the earlier runbooks. The rules of the session are in `notes/PI_PHASE1_PREREG_2026-12-04.md` (section 4); this runbook changes none of them. Its steps follow `notes/PI_THERMAL_SESSION_RUNBOOK_2026-10-31.md` (the same sender, receiver and load runner) and `notes/PI_PROC_TRIALS_RUNBOOK_2026-11-10.md` (the logger with `--hw`); where a step is unchanged, the section of the thermal runbook is named and its text holds.

How to read it. Every command sits in its own block and is followed by a line that starts "What you should see". That line says one of three things: **Seen** (an earlier note recorded it on this Pi), **Read from the code, not tested** (taken from the repository's code, never run on the Pi in this form), or **Not tested on this Pi**. Anything else you see is a reason to stop and write it down (section 11), not to improvise.

**Never tried before: the sender, the receiver, the logger with `--hw` and the load runner all running at the same time.** The rehearsal of section 6 is the first time. If the logger cannot run beside the sender, the session is still scored from the receiver log and the load runner's log; only the hardware rows (QW-2) are lost (pre-registration, 4.10).

Placeholders, never replaced inside a file of the repository: `<LAPTOP_IP>` the laptop's IPv4 address on the hotspot; `<PI_IP>` the Pi's IPv4 address on the hotspot; `<PI_USER>` the user name chosen in Raspberry Pi Imager; `<PI_HOST>` the name or address you use for `ssh`; `<TOKEN>` the token of this sitting, which is never written down; `<time>` the time stamp in a file name.

## 0. Rules to keep

- Do not change the Ditto port-forwards to listen on all network interfaces or on any LAN address. This sitting does not need Ditto: the receiver is started with `--dry-run` (section 7, step 2). Start, stop or change nothing in the cluster.
- The token is like a password: never in a file, a command line, a message or git. Make a fresh one for this sitting.
- Do not edit, rename or delete any file of section 2, on the laptop or on the Pi, once the hashes have been checked. If something is wrong, stop and write it down.
- Do not open, edit or save the copies of the logs after section 9. A program that offers to save is the danger; say no.
- **The schedule is never restarted and no phase is repeated.** There is no allowed restart in this session (the thermal runbook had one; this one has none). If it is misaligned or stops, it is scored as it is (pre-registration, 4.10).
- **Hard stop: 5 hours after the start of your block.** The real session must be started no later than 3 hours after the start of the block; if it is not, do not start it (the run, the tail, the copy-back and the shutdown would not fit in 5 hours). Write down the time you start your block.
- Do not touch `.git`, the cluster, `minikube` or `helm` during the sitting. Do not read or edit any other file of the repository.
- Stop and remove the firewall rule when you finish (section 10).

## 1. What you need

- The laptop (Windows), plugged in, with Windows sleep and the screen timeout set to "never" for the sitting (restore them in section 10). If the laptop sleeps, the receiver stops and readings are lost for good (section 8). Keep the phone awake and plugged in too.
- The Raspberry Pi 3 B+ with its mains adapter and the phone as the hotspot (it must give the Pi internet access, for the clock).
- A stopwatch (the phone). No room thermometer is needed (decision D-8).
- Laptop windows: **W1** PowerShell for the receiver (the token lives here); **W2** PowerShell as Administrator, for the firewall rule only; **W3** PowerShell for copying and hashing. Do not click inside W1 while the receiver runs: a click starts text selection, which pauses the program until you press Esc.
- Pi windows, all ordinary `ssh` windows: **S** the sender; **G** the logger; **T** the load runner; **L** a window used only to look and to run the checks (open it first; the others later).
- Windows 11 includes `ssh` and `scp`.

**Time plan** (my estimates; the block is 4 to 5 hours and has no repeat).

| from the start of the block | what |
|---|---|
| 0:00 | switch the Pi on at once (it must idle at least 30 minutes before the schedule starts); sections 3 and 4 |
| 0:30 | section 5, the checks on the Pi |
| 0:45 | section 6, the rehearsal of the whole chain (about 15 minutes) and a 10 minute wait |
| 1:15 | section 7, steps 1 to 5: the real session starts at about 1:30 and **no later than 3:00** |
| about 2:35 | the schedule ends (63.9 minutes), 5 minutes of tail, then section 8 |
| about 2:50 | section 9: the facts, the copy back, the hashes |
| about 3:15 | section 10: shutdown and clean-up |

## 2. The files and their hashes

Hashes of the files as they are on the laptop (SHA-256 of the bytes on disk, as in the thermal runbook; `twin/__init__.py` has Windows line endings on this laptop and the hash is of that file). The first eight are copied to the Pi, and only those. A file whose hash differs is the wrong version: do not use it. A test (`tests/test_blind_session_runbook.py`) compares this table with the files on disk.

| file | SHA-256 | what it is |
|---|---|---|
| `pi/stimulus.py` | `78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8` | the load generator, unchanged since run 1 |
| `pi/pi_sender.py` | `7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee` | the sender |
| `pi/proc_sampler.py` | `5f69ef4e9e367cf37c827a6f16ea1ec009ff05b99b3f96adc9d6b79a5fe9800b` | the logger imports it |
| `pi/proc_logger.py` | `c698f9b4cb17a610eeb0ce7bd52692c55206aba2681c44084dcd20f040b29e34` | the logger (with `--hw`) |
| `twin/__init__.py` | `813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67` | the sender imports `twin` |
| `twin/pi_protocol.py` | `3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c` | the sender imports it |
| `pi/stimulus_schedule.blind_2026-12-06.json` | `303f6bf3a505faa6cff6b0da4dd1b991f55342e4133f8e867a8b1a512c03a40e` | the registered schedule, 19 phases, 3835 s |
| `pi/stimulus_schedule.thermal_rehearsal_cpu.json` | `c46d0e0d1cbd1ef0cbac56a5f3970cd172ad47971327914ed1be2c8ef7ef670e` | the rehearsal schedule: 30 s idle, 45 s at 25 %, 45 s idle |

**Check on the laptop (W3, from the repo folder).**

```powershell
$sums = @'
78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8  pi/stimulus.py
7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee  pi/pi_sender.py
5f69ef4e9e367cf37c827a6f16ea1ec009ff05b99b3f96adc9d6b79a5fe9800b  pi/proc_sampler.py
c698f9b4cb17a610eeb0ce7bd52692c55206aba2681c44084dcd20f040b29e34  pi/proc_logger.py
813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67  twin/__init__.py
3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c  twin/pi_protocol.py
303f6bf3a505faa6cff6b0da4dd1b991f55342e4133f8e867a8b1a512c03a40e  pi/stimulus_schedule.blind_2026-12-06.json
c46d0e0d1cbd1ef0cbac56a5f3970cd172ad47971327914ed1be2c8ef7ef670e  pi/stimulus_schedule.thermal_rehearsal_cpu.json
'@
foreach ($line in ($sums -split "`r?`n")) {
  if (-not $line.Trim()) { continue }
  $want, $path = $line -split '  ', 2
  $got = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLower()
  '{0}  {1}' -f $(if ($got -eq $want) { 'OK  ' } else { 'FAIL' }), $path
}
```

What you should see: eight lines, each starting `OK`. Not tested on this Pi (the laptop side). Any `FAIL` means the file on the laptop is not the one this runbook was written for: stop.

## 3. One network, the firewall rule, the token

Do section 3 of the thermal runbook, with one change: the firewall rule has the name `pi-blind-session`. In short:

**3.1 One network only: the phone hotspot.** Turn on the hotspot, connect the laptop's Wi-Fi to it, unplug any Ethernet cable and turn any VPN off. **Switch the Pi on now.** The Pi's Wi-Fi configuration was not recorded; this runbook cannot tell you how it joins.

```powershell
ipconfig
```

What you should see: one adapter, the laptop's Wi-Fi, with an `IPv4 Address`; note it as `<LAPTOP_IP>` (read it again each sitting). Not tested on this Pi.

```powershell
ping -4 <PI_HOST>
```

What you should see: replies, with the address of the Pi; note the IPv4 address as `<PI_IP>`. Some phone hotspots stop devices from talking to each other ("client isolation"); that is the first suspect if the sender cannot reach the receiver.

**3.2 The firewall rule (W2, Administrator).** First look at what exists; remove a leftover `pi-` rule of an earlier sitting with the command of section 10 (using its name).

```powershell
Get-NetFirewallRule -DisplayName "pi-*" | Format-Table DisplayName, Enabled, Direction, Action
```

```powershell
New-NetFirewallRule -DisplayName "pi-blind-session" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -RemoteAddress <PI_IP> -Profile Any
```

What you should see: a block of properties for the new rule, with `Enabled : True` and `RemoteAddress : <PI_IP>`. If the Pi or the laptop reconnects and gets a new address, remove the rule and make it again. Not tested on this Pi.

**3.3 The token of this sitting (W1, repo folder).**

```powershell
venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

```powershell
$env:PI_SHARED_TOKEN = Read-Host "Paste the token"
```

What you should see: one line of 43 characters, then the prompt `Paste the token:`; paste it and press Enter; nothing is echoed back. The variable exists only in W1. Not tested on this Pi.

## 4. Copy the files to the Pi, and check them there

**4.1** Check the hashes on the laptop first (section 2). Only if all eight are `OK`:

```powershell
ssh <PI_USER>@<PI_HOST> "mkdir -p ~/digi-twin/pi ~/digi-twin/twin"
```

```powershell
scp pi/stimulus.py pi/pi_sender.py pi/proc_sampler.py pi/proc_logger.py pi/stimulus_schedule.blind_2026-12-06.json pi/stimulus_schedule.thermal_rehearsal_cpu.json <PI_USER>@<PI_HOST>:~/digi-twin/pi/
```

```powershell
scp twin/__init__.py twin/pi_protocol.py <PI_USER>@<PI_HOST>:~/digi-twin/twin/
```

What you should see: six lines, then two lines, each ending `100%`. Seen in the bring-up runbook for `ssh` and `scp` (`notes/PI_BRINGUP_RUNBOOK_2026-10-11.md`, section 5); not tested with these files. Nothing else is copied.

**4.2 Check the hashes on the Pi.** Open the look window **L**.

```powershell
ssh <PI_USER>@<PI_HOST>
```

```bash
cd ~/digi-twin
set -o noclobber
cat > SHA256SUMS_blind.txt <<'EOF'
78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8  pi/stimulus.py
7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee  pi/pi_sender.py
5f69ef4e9e367cf37c827a6f16ea1ec009ff05b99b3f96adc9d6b79a5fe9800b  pi/proc_sampler.py
c698f9b4cb17a610eeb0ce7bd52692c55206aba2681c44084dcd20f040b29e34  pi/proc_logger.py
813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67  twin/__init__.py
3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c  twin/pi_protocol.py
303f6bf3a505faa6cff6b0da4dd1b991f55342e4133f8e867a8b1a512c03a40e  pi/stimulus_schedule.blind_2026-12-06.json
c46d0e0d1cbd1ef0cbac56a5f3970cd172ad47971327914ed1be2c8ef7ef670e  pi/stimulus_schedule.thermal_rehearsal_cpu.json
EOF
sha256sum -c SHA256SUMS_blind.txt
```

What you should see: eight lines `pi/stimulus.py: OK` and so on, and no `FAILED` and no `WARNING`. Not tested on this Pi. If the sums file already exists from an earlier try, `noclobber` refuses and you run only the last line. If anything is `FAILED`: do not start anything; copy that file again (4.1) and re-check.

## 5. Checks on the Pi (window L)

**5.1 One network on the Pi.**

```bash
ip -4 -br addr
```

What you should see: the loopback line and one Wi-Fi line with an IPv4 address (that is `<PI_IP>`). Not tested on this Pi.

**5.2 The helper that reads the load runner's log** (create it once; it only reads).

```bash
cat > check_stimulus_logs.py <<'PY'
import json, sys

def load(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]

def num(x, fmt="%.2f"):
    return "None" if x is None else fmt % x

for path in sys.argv[1:]:
    ev = load(path)
    counts = {}
    for e in ev:
        counts[e["type"]] = counts.get(e["type"], 0) + 1
    ends = [e for e in ev if e["type"] == "end"]
    starts = [e for e in ev if e["type"] == "start"]
    print(path)
    print("  events: " + " ".join("%s=%d" % kv for kv in sorted(counts.items())))
    if ends:
        print("  end: %s, phases_completed=%s" % (ends[-1]["reason"], ends[-1]["phases_completed"]))
    else:
        print("  end: NO END EVENT (still running, or killed)")
    if starts:
        s = starts[0]
        print("  start: n_workers=%s n_cpus=%s pinned_cpus=%s total_s=%s max_temp_c=%s" % (
            s["n_workers"], s["n_cpus"], s["pinned_cpus"], s["total_s"], s["max_temp_c"]))
    for e in ev:
        if e["type"] == "phase_end":
            line = "  %-12s %-11s wall_s=%s" % (e["name"], e["status"], num(e["wall_s"]))
            if e.get("achieved_total_percent") is not None:
                line += " achieved_total_percent=%s" % num(e["achieved_total_percent"])
            print(line)
        elif e["type"] in ("warning", "phase_refused"):
            print("  !! %s: %s" % (e["type"], e.get("message") or e.get("reason")))
PY
```

What you should see: the prompt returns with no output. Not tested on this Pi (the helper of the thermal runbook, section 5.2, reduced to one log). Use it as `python3 check_stimulus_logs.py <log>`.

**5.3 The state of the Pi.** Run this block with `TAG=before_rehearsal` now, `TAG=before_real` in section 7, and `TAG=after_real` in section 8. A tag that already exists is refused by `noclobber`; use a new tag, never delete.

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

What you should see: six lines: the date in UTC; `throttled=0x0`; `temp_c 48.312`; `MemTotal`; `MemAvailable`; `System clock synchronized: yes`. Seen: the format (thermal runbook, section 5.3). Judge it as there: **Clock** `yes` is required before the real session (wait two or three minutes and read again if `no`; if it stays `no`, do not start). A set under-voltage bit (`0x1` or `0x10000`) is a run problem: write it down. The "has occurred" bits stay set until the Pi reboots.

**5.4 The plan of the real schedule, ON THE PI.**

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.blind_2026-12-06.json --print-plan
```

What you should see: `stimulus plan (no shuffle): 19 phases`, then 19 numbered lines (`open_idle` idle 600 s first, `hot_hold` 100 % for 300 s and `close_rest` idle 600 s last), then `total 3835 s (63.9 min); hard cap 7200 s`. CPU lines say `4 workers`; the Pi should say it has 4 cpus. The command exits 0 and starts nothing and writes nothing. Read from the code, not tested on the Pi.

## 6. The rehearsal of the whole chain (about 15 minutes)

The rehearsal runs the small schedule `pi/stimulus_schedule.thermal_rehearsal_cpu.json` (120 s) with the receiver, the sender and the logger all running. It checks that they start, log and stop cleanly **together**. **Its data are never used for any result.** The rehearsal receiver writes its own run log; the real session will start a new receiver and a new run log, and you will give the scorer the real one by name.

Order of starting: receiver (W1), sender (S), logger (G), then the load runner (T).

```powershell
venv\Scripts\python.exe twin\pi_receiver.py --bind <LAPTOP_IP> --dry-run
```

What you should see (W1): `Listening on <LAPTOP_IP>:8765 ... dry run ... run log: ...\notes\_pi_runs\receiver_<time>.jsonl`. **Write down this file name as the REHEARSAL receiver log.** Read from the code, not tested in this form; the first line was seen in the bring-up runbook.

In window S:

```bash
cd ~/digi-twin
set -o noclobber
read -s -p "Paste the token: " PI_SHARED_TOKEN; export PI_SHARED_TOKEN; echo
python3 pi/pi_sender.py --receiver http://<LAPTOP_IP>:8765 > sender_rehearsal_stdout.log 2> sender_rehearsal_stderr.log
```

What you should see in window S: nothing; the prompt does not return. On the laptop (W1): `POST /v1/probe -> 200` lines, then a line every 3 s `seq=<n> applied ditto=disabled features=<n>`. Seen in the bring-up runbook, section 6 (the receiver lines); `ditto=disabled` is what `--dry-run` prints (read from the code).

In window G:

```bash
cd ~/digi-twin
set -o noclobber
python3 pi/proc_logger.py --out rehearsal_logger.jsonl --interval 3.0 --hw --hw-every 15
```

What you should see in window G: nothing; the prompt does not return. Seen: the logger with these options on Saturday 2026-11-14 (`notes/PI_PROC_TRIALS_RUNBOOK_2026-11-10.md`, section 6). Wait 30 seconds, then in window T:

```bash
cd ~/digi-twin
set -o noclobber
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_rehearsal_cpu.json --out stimulus_rehearsal.jsonl
```

What you should see (window T): nothing for about 120 s, then `stimulus finished: completed (log stimulus_rehearsal.jsonl)`, and the prompt. Read from the code, not tested with the other three running.

After the `finished` line, wait 30 seconds, then press Ctrl+C **once** in each of S, G and W1 (and nothing else), in this order: S, G, W1. Then in window L:

```bash
cd ~/digi-twin
python3 check_stimulus_logs.py stimulus_rehearsal.jsonl
cat sender_rehearsal_stderr.log
grep -c '"hw"' rehearsal_logger.jsonl
tail -n 1 rehearsal_logger.jsonl | cut -c1-160
pgrep -af "stimulus.py|pi_sender|proc_logger"; echo "pgrep exit $?"
```

What you should see: the helper's `events: end=1 phase_end=3 phase_start=3 start=1`, `end: completed, phases_completed=3`, `n_workers=4 ... pinned_cpus=[0, 1, 2, 3]`, three phases `completed`, `achieved_total_percent` near 25 for `x01_c25_m100`, no `!!` line; in the sender's stderr two clock lines (`ntp check (start)` and `ntp check (end)`) and no `WARN`; a count of about 10 to 14 for `"hw"` (the logger's start line also contains it); the last logger line is a sample or an end record; then no process line and `pgrep exit 1`. Read from the code, not tested on the Pi.

**Go / no-go.** **Go** only if all of this is true; otherwise **no-go**: write down what happened and change nothing.

| # | condition | where you read it |
|---|---|---|
| 1 | the load runner log has `start` and `end: completed, phases_completed=3`, exit code 0 | helper, `echo $?` |
| 2 | the receiver (W1) printed a `seq=... applied` line about every 3 s for the whole rehearsal, no long pause | W1 |
| 3 | the sender's stderr has both clock lines, no `WARN` | `cat` |
| 4 | the logger file has hardware rows (`"hw"` count of about 10 or more) | `grep -c` |
| 5 | no process is left | `pgrep` |

If only condition 4 fails (the logger could not read the hardware), you may still go: write it down; QW-2 will be NOT DECIDABLE. If the logger breaks the sender (condition 2 or 3 fails with the logger running), **go without the logger** and write it down: the registered session is scored from the receiver log and the load runner's log alone.

After the rehearsal, **wait ten minutes** (a runbook step, not a rule) so that the Pi cools, then go to section 7.

## 7. The real session

The real session is 3835 s (63.9 min). Its nominal timeline, in minutes after you press Enter for the load runner (from the pre-registration, 4.3; a test compares this table with the schedule file):

| time | phase | what starts |
|---|---|---|
| 0:00 | open_idle | idle, 600 s |
| 10:00 | p01 | 35 % |
| 12:30 | p02 | 85 % |
| 13:10 | p03 | 10 % |
| 15:10 | p04 | 60 % |
| 19:10 | p05 | 100 % |
| 19:35 | p06 | idle |
| 21:05 | p07 | 20 % |
| 24:25 | p08 | 70 % |
| 25:25 | p09 | 45 % |
| 28:25 | p10 | 95 % |
| 30:25 | p11 | 5 % |
| 31:25 | p12 | idle |
| 37:25 | p13 | 55 % |
| 37:55 | p14 | 30 % |
| 42:25 | p15 | 80 % |
| 43:55 | p16 | idle |
| 48:55 | hot_hold | 100 %, the hot hold, 300 s |
| 53:55 | close_rest | idle, 600 s |
| 63:55 | end | the load runner ends |

**Step 1. The state of the Pi.** In window L run 5.3 with `TAG=before_real`. Go only if the clock is synchronized and no under-voltage bit is set. Write down the temperature. **Operational start criterion** (a runbook step, not a scoring rule: it removes nothing from the analysis): start when `temp_c` is 52.0 C or lower. If it is higher, re-read every 5 minutes for up to 20 minutes (new tags `before_real_2`, `before_real_3`) and start as soon as a read is 52.0 C or lower; if it is still higher after 20 minutes, start anyway and write the temperature down. Check the time against the block: the real session must start by 3:00.

**Step 2. The receiver, a NEW one (W1, repo folder, token set in 3.3).** `--dry-run`: no Ditto is needed and the samples in the run log are the same except for the `ditto` field. Write "not live" in your notes. Press Ctrl+C once in the rehearsal's W1 first if it is still running.

```powershell
venv\Scripts\python.exe twin\pi_receiver.py --bind <LAPTOP_IP> --dry-run
```

What you should see: `Listening on ... run log: ...\notes\_pi_runs\receiver_<time>.jsonl`. **Write down this file name: it is the RECEIVER LOG OF THE SESSION.** It is a different file from the rehearsal's.

**Step 3. The sender (window S).**

```bash
cd ~/digi-twin
set -o noclobber
read -s -p "Paste the token: " PI_SHARED_TOKEN; export PI_SHARED_TOKEN; echo
python3 pi/pi_sender.py --receiver http://<LAPTOP_IP>:8765 > sender_blind_stdout.log 2> sender_blind_stderr.log
```

What you should see in window S: nothing; the prompt does not return. On the laptop (W1), a line every 3 s. Keep this window open and untouched for the whole session: closing it, or losing the connection, stops the sender (section 8).

**Step 4. The sender's start clock check (window L).**

```bash
cat sender_blind_stderr.log
```

What you should see: exactly one line, `ntp check (start): adjtimex rc=0 status=0x2001 maxerror_us=<n> -> True; timedatectl -> True`, and no `WARN` line. Go only if both verdicts are `True`.

**Step 5. The logger (window G), then the load runner (window T).**

```bash
cd ~/digi-twin
set -o noclobber
python3 pi/proc_logger.py --out blind_logger.jsonl --interval 3.0 --hw --hw-every 15
```

What you should see in window G: nothing; the prompt does not return. Start it **before** the load runner and let it run alone for at least 30 s (the sender has been running for more than 60 s by now).

```bash
cd ~/digi-twin
set -o noclobber
python3 pi/stimulus.py --schedule pi/stimulus_schedule.blind_2026-12-06.json --out stimulus_blind.jsonl
```

What you should see (window T): nothing for the whole session; the command prints only when it ends. **Press Enter and start the stopwatch at the same moment; write down the clock time.**

**Step 6. Check at once (window L), in the first minute.**

```bash
python3 check_stimulus_logs.py stimulus_blind.jsonl
```

What you should see: `events: phase_start=1 start=1`, `end: NO END EVENT (still running, or killed)`, `n_workers=4 ... pinned_cpus=[0, 1, 2, 3]`, `total_s=3835`. If the file is missing or the runner refused (`REFUSED`, exit 3, no file), see section 11. There is no restart of a running schedule.

**Step 7. While it runs (63.9 minutes).** Do nothing to the Pi. Do not run the facts of section 9 now: they would add load. Watch W1: a line every 3 s. Keep the laptop awake; keep the phone on; do not click inside W1. Write down any disconnect, any pause of the receiver lines, the time and what you did. If the load runner reaches 80 C it stops by itself (section 8.3).

## 8. The end, a stop, and what to do when something breaks

**8.1 Normal end.** About 63.9 minutes after step 5, window T prints `stimulus finished: completed (log stimulus_blind.jsonl)`. Run `echo $?`: `0`. Then start the stopwatch and let the sender, the logger and the receiver run **5 more minutes**. Then, in this order:

1. Window S: press Ctrl+C **once** and wait until the prompt returns (the sender writes its end check after Ctrl+C and not after any other stop).
2. Window G: press Ctrl+C **once**; it prints `proc_logger finished: SIGINT (...)` (exit code 1 after Ctrl+C is normal).
3. Laptop W1: press Ctrl+C once; the receiver prints `stopping`.
4. Window L: run 5.3 with `TAG=after_real`; then `cat sender_blind_stderr.log`, `tail -n 1 sender_blind_stdout.log`, and `python3 check_stimulus_logs.py stimulus_blind.jsonl`.

What you should see: in `sender_blind_stderr.log` two lines, `ntp check (start)` and `ntp check (end)`, no `WARN`; the last line of the stdout log, `<HH:MM:SSZ> done: <n> sent ok, <m> failed` (copy it into your notes); the helper: `events: end=1 phase_end=19 phase_start=19 start=1`, `end: completed, phases_completed=19`, 19 phases `completed`.

**8.2 You decide to stop early.** One Ctrl+C in window T, wait for `stimulus finished: SIGINT`, then stop S, G and W1 as in 8.1 (after the 5 minutes). A second Ctrl+C does nothing useful. The partial session is scored as it is; it is not restarted.

**8.3 The load runner stops on 80 C.** Window T prints `stimulus finished: thermal-limit (log ...)` and the exit code is 1. Do this: (1) write down the clock time and the temperature; (2) leave the sender, the logger and the receiver running for 5 more minutes, because the fall in temperature is part of the record; (3) stop them as in 8.1; (4) do not restart anything; (5) leave the Pi switched on, idle and unmoved until it has cooled; do not shut it down at once. The guard has never fired on this Pi. The hot hold is the last load phase on purpose.

**8.4 The SSH session drops.** A dropped `ssh` window sends `SIGHUP` to what runs in it. Read from the code, not tested: a **load-runner window** (T): it stops its workers cleanly and writes `end` with reason `SIGHUP`; keep the sender, logger and receiver running 5 more minutes and stop them as in 8.1; do not restart. The **sender window** (S): the sender ends at once with no end check; do not restart it (a restart would make a new session with a gap); keep the load runner going and report an incomplete session. The **logger window** (G): the logger ends; the primary stream is not affected; QW-2 is then NOT DECIDABLE for the part after the loss.

**8.5 The laptop sleeps.** The receiver stops accepting and the sender prints `send failed` for each sample; those readings are lost for good. Wake the laptop (press a key; do not click in W1) and check that the `seq=<n> applied` lines resume. Write down the start and end times of the gap. If they do not resume, the hotspot probably gave the laptop or the Pi a new address (section 11); a new sender target needs a sender restart, so treat it as the sender-window case of 8.4.

**8.6 The 5 hour stop.** If 5 hours have passed since the start of your block, stop everything with one Ctrl+C per window (T first), skip section 9's facts, copy back what exists (section 9), shut down (section 10).

## 9. The facts, the copy back, the hashes

**9.1 The read-only facts** (window L; only after everything has stopped). They feed the Phase 2 decision; they are not scored.

```bash
cd ~/digi-twin
{ echo "== default target"; systemctl get-default
  echo "== programs"
  for p in chromium chromium-browser firefox libreoffice soffice; do if command -v $p >/dev/null; then echo "$p: found"; else echo "$p: not found"; fi; done
  echo "== os and kernel"; head -n 3 /etc/os-release; uname -r
  echo "== vcgencmd"; command -v vcgencmd; vcgencmd version
  echo "== memory and disk"; grep -E '^(MemTotal|MemAvailable):' /proc/meminfo; df -h ~/digi-twin | tail -n 1
  echo "== files"; sha256sum pi/stimulus.py pi/pi_sender.py pi/proc_sampler.py pi/proc_logger.py twin/__init__.py twin/pi_protocol.py
} > pi_facts_blind.txt 2>&1
cat pi_facts_blind.txt
```

What you should see: `multi-user.target` means the Pi boots to a text console; `graphical.target` means a desktop. Each program `found` or `not found`. Not tested on this Pi (standard tools). Nothing here changes anything.

**9.2 The hash of each file on the Pi** (window L):

```bash
sha256sum stimulus_blind.jsonl blind_logger.jsonl sender_blind_stdout.log sender_blind_stderr.log pi_state_before_real.txt pi_state_after_real.txt pi_facts_blind.txt stimulus_rehearsal.jsonl rehearsal_logger.jsonl sender_rehearsal_stdout.log sender_rehearsal_stderr.log pi_state_before_rehearsal.txt
```

What you should see: twelve lines `<64 hex digits>  <file name>`. Copy them (select, copy). If you re-read the temperature in step 1, add the extra `pi_state_before_real_<n>.txt` files.

**9.3 Copy to the laptop** (W3, repo folder). First check that no target name exists:

```powershell
$names = 'stimulus_blind.jsonl','blind_logger.jsonl','sender_blind_stdout.log','sender_blind_stderr.log','pi_state_before_real.txt','pi_state_after_real.txt','pi_facts_blind.txt','stimulus_rehearsal.jsonl','rehearsal_logger.jsonl','sender_rehearsal_stdout.log','sender_rehearsal_stderr.log','pi_state_before_rehearsal.txt'
foreach ($n in $names) { if (Test-Path "notes\_pi_runs\${n}") { "EXISTS, do not copy over: $n" } }
```

What you should see: nothing printed. A line `EXISTS` means a name is taken: stop and ask.

```powershell
foreach ($n in $names) { scp "<PI_USER>@<PI_HOST>:~/digi-twin/${n}" "notes\_pi_runs\${n}" }
```

What you should see: twelve `100%` lines. The receiver log of the session and the rehearsal's receiver log are already in `notes\_pi_runs\`.

**9.4 Check the copies against the Pi's hashes.** Paste the lines you copied into the here-string, replacing the placeholder line:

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

What you should see: twelve lines starting `OK`. A `FAIL` means a copy differs from the original: copy that file again under a new name.

Then print the hashes of the three files the scorer reads, from the laptop, **before anyone opens them**, and write them in your notes:

```powershell
Get-FileHash -Algorithm SHA256 notes\_pi_runs\receiver_<time>.jsonl, notes\_pi_runs\stimulus_blind.jsonl, notes\_pi_runs\blind_logger.jsonl | Format-Table Hash, Path
```

Last, mark the copies read-only and then leave them alone (replace `<time>` by the real receiver log name):

```powershell
foreach ($n in $names) { Set-ItemProperty -LiteralPath "notes\_pi_runs\${n}" -Name IsReadOnly -Value $true }
Set-ItemProperty -LiteralPath "notes\_pi_runs\receiver_<time>.jsonl" -Name IsReadOnly -Value $true
```

**Do not open, edit or save the copies in any program.** The scorer reads them. The rehearsal files are kept only as evidence of the go decision; they are never analysed.

## 10. Shutdown and clean-up

1. Window L: `sudo shutdown now`, then wait until the Pi's green light has stopped flickering before pulling the plug.

```bash
sudo shutdown now
```

2. Close all four `ssh` windows (this also drops `PI_SHARED_TOKEN` on the Pi).
3. Laptop W2 (Administrator): remove the firewall rule and check that it is gone.

```powershell
Remove-NetFirewallRule -DisplayName "pi-blind-session"; Get-NetFirewallRule -DisplayName "pi-*"
```

What you should see: no output from the second command. If a rule of an earlier sitting is listed, remove it too with its name.

4. Laptop W1: clear the token, the screen and the clipboard.

```powershell
Remove-Item Env:PI_SHARED_TOKEN; Clear-Host
```

Then copy any other text over the clipboard (the token went through it) and close W1, W2 and W3.
5. Turn the hotspot off. Put the laptop's sleep and screen settings back.

## 11. If it goes wrong

Use section 11 of the thermal runbook for hash failures, `REFUSED`, existing output names, leftover processes, sender errors (`send failed`, HTTP 401), the clock check and a receiver window that stops printing. Differences in this session: there is no allowed restart of the schedule; the logger may be dropped if it breaks the sender (section 6); a failure in the real session is reported as it is.

| You see | What to do |
|---|---|
| `proc_logger` prints an error at start, or the sender slows or fails once the logger runs | in the rehearsal: go without the logger (section 6). In the real session: leave it; write down the time |
| `throttled` shows `0x1` or `0x10000` | under-voltage was detected (the mains adapter or the cable): write it down; before the session fix it and reboot |
| the load runner ended with `thermal-limit` | section 8.3 |
| the Pi cannot be reached by `ssh` at all | do not switch the Pi off and on during a run; write down the time; the load runner and the sender go on by themselves if the Pi is up |

## 12. What to write down with the session

The conditions change the meaning of the numbers: network = phone hotspot; the date and local time of the start of your block, of the Enter for the load runner, and of every stop; the name of the receiver log of the session and of the rehearsal; the temperature and `throttled` before and after (the state files), and the temperature at the start with any re-reads of step 1; "not live" (the receiver ran with `--dry-run`); whether the logger ran in the real session; the `done:` line of the sender; every disconnect, pause, warning and action with its time; the room (door, window, fan, where the Pi lies, the case if any); the SHA-256 of every copied file; anything you had to change to make a step work.

## 13. After the sitting (done by CC, not by you)

CC computes nothing before the scorer runs. With your go, and with the three hashes of 9.4 written down, the scorer is run **once**, from the repo folder (the names in angle brackets are the files of this sitting):

```powershell
venv\Scripts\python.exe -I -B scripts/score_pi_blind_session.py --receiver notes\_pi_runs\receiver_<time>.jsonl --stimulus notes\_pi_runs\stimulus_blind.jsonl --logger notes\_pi_runs\blind_logger.jsonl --out-md notes\PI_BLIND_SESSION_RESULTS_2026-12-06.md --out-json notes\PI_BLIND_SESSION_RESULTS_2026-12-06.json
```

What you should see: three `input ... sha256_lf ...` lines, then `wrote ... labels ...`. The scorer refuses to overwrite and stops with an error if any pinned file differs (exit 3). If you ran without the logger, leave out `--logger`.
