# Pi thermal session: runbook (written 2026-10-31)

**Not run. No new-session data exists.** Written before the session, from the code and from earlier notes. Two instances of `pi/stimulus.py` have never run on the Pi at the same time: every statement below about the Pi that has not been seen is marked "Read from the code, not tested". The rules of the session are in `notes/PI_THERMAL_RULES_2026-10-31.md` (with its amendments); this runbook changes none of them. Style and many steps come from `notes/PI_BRINGUP_RUNBOOK_2026-10-11.md` and `notes/PI_SESSION1_PLAN_2026-10-13.md`.

How to read it. Every command sits in its own block and is followed by a line that starts "What you should see". That line says one of three things: **Seen** (an earlier note recorded it on this Pi; the note is named), **Read from the code, not tested** (taken from the repository's code, never run on the Pi in this form), or **Not tested on this Pi** (a standard tool; not from any file of the repository). Anything else you see is a reason to stop and write it down (section 11), not to improvise.

Placeholders, never replaced inside a file of the repository: `<LAPTOP_IP>` the laptop's IPv4 address on the hotspot; `<PI_IP>` the Pi's IPv4 address on the hotspot; `<PI_USER>` the user name chosen in Raspberry Pi Imager; `<PI_HOST>` the name or address you use for `ssh` (the bring-up runbook used a `.local` name); `<TOKEN>` the token of this sitting, which is never written down; `<time>` the time stamp in a file name.

## 0. Rules to keep

- Do not change the Ditto port-forwards to listen on all network interfaces or on any LAN address (Ditto still has its default login).
- The token is like a password: never in a file, a command line, a message or git. It travels over plain HTTP. Make a fresh one for this sitting and use it for nothing else.
- Do not edit, rename or delete any file of section 2, on the laptop or on the Pi, once the hashes have been checked. If something is wrong, stop and write it down.
- Do not open, edit or save the copies of the logs after section 9. A program that offers to save is the danger; say no.
- No hold is re-run and no threshold is changed to get a result (rules, section 7, A2). The one allowed restart is in section 7, step 6, and only while nothing but the 300 s idle start has run.
- Stop and remove the firewall rule when you finish (section 10).
- Do not touch `.git`, the cluster, `minikube` or `helm` during the sitting. Do not read or edit any other file of the repository.

## 1. What you need

- The laptop (Windows), plugged in, with Windows sleep and the screen timeout set to "never" for the sitting (restore them in section 10). The sitting is about 3.5 hours; if the laptop sleeps, the receiver stops and readings are lost for good (section 8). Whether your phone's hotspot stays up with the screen locked is **not verified**: keep the phone awake and plugged in too.
- The Raspberry Pi 3 B+ with its power supply and the phone as the hotspot (it must give the Pi internet access, for the clock; that is **not verified** for your phone).
- The Ditto stack and port-forwards running, because the receiver is started live (section 7, step 2; bring-up runbook section 8, step 1).
- A stopwatch (the phone).
- Laptop windows: **W1** PowerShell for the receiver (the token lives here); **W2** PowerShell as Administrator, for the firewall rule only; **W3** PowerShell for copying and hashing. Do not click inside W1 while the receiver runs: a click starts text selection, which pauses the program until you press Esc.
- Pi windows, all ordinary `ssh` windows (the Pi has no tmux): **S** the sender; **C** the CPU instance; **M** the memory instance; **L** a window used only to look and to run the checks (open it first; the others later).
- Windows 11 includes `ssh` and `scp`.

## 2. The files and their hashes

Hashes computed on 2026-10-31 on the laptop with SHA-256. The first eight files are copied to the Pi, and only those; the rules note stays on the laptop and is listed because a file cannot contain its own hash (the new hash of the amended rules note is given here and in the report of this work). A file whose hash differs is the wrong version: do not use it.

| file | SHA-256 | what it is |
|---|---|---|
| `pi/stimulus.py` | `78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8` | the load generator, unchanged since run 1 |
| `pi/pi_sender.py` | `7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee` | the sender |
| `twin/__init__.py` | `813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67` | the sender imports `twin` |
| `twin/pi_protocol.py` | `3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c` | the sender imports it |
| `pi/stimulus_schedule.thermal_cpu.json` | `39c805a6e404930771f52cec09b6dad7fce04891460a645da80cf72a24d9341e` | the real CPU schedule, 29 phases, 6360 s |
| `pi/stimulus_schedule.thermal_mem.json` | `3cc12f1649380921c05dc25d5354e22ed034fe945c8e0f122e59b8364a09a376` | the real memory schedule, 29 phases, 6360 s |
| `pi/stimulus_schedule.thermal_rehearsal_cpu.json` | `c46d0e0d1cbd1ef0cbac56a5f3970cd172ad47971327914ed1be2c8ef7ef670e` | rehearsal, CPU, 3 phases, 120 s |
| `pi/stimulus_schedule.thermal_rehearsal_mem.json` | `1c8113e15d2cd011af9bad6cc14cd70b56d9fb3d4e89217b621edd09288c8067` | rehearsal, memory, 3 phases, 120 s |
| `notes/PI_THERMAL_RULES_2026-10-31.md` | `ed02047f116465d4462488a90744f184c42cd8b1e63febdf794161de67fdad83` | the rules, after the amendments A1 to A6 (before them: `b05e699aab2905606c10e765c1790c35551d5d23093d8032a00ef34879ed019c`); laptop only |

`tests/test_thermal_rehearsal_schedules.py` compares this table, and every hash written below, with the files on disk.

**Check on the laptop (W3, from the repo folder).** The block below prints one line per file.

```powershell
$sums = @'
78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8  pi/stimulus.py
7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee  pi/pi_sender.py
813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67  twin/__init__.py
3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c  twin/pi_protocol.py
39c805a6e404930771f52cec09b6dad7fce04891460a645da80cf72a24d9341e  pi/stimulus_schedule.thermal_cpu.json
3cc12f1649380921c05dc25d5354e22ed034fe945c8e0f122e59b8364a09a376  pi/stimulus_schedule.thermal_mem.json
c46d0e0d1cbd1ef0cbac56a5f3970cd172ad47971327914ed1be2c8ef7ef670e  pi/stimulus_schedule.thermal_rehearsal_cpu.json
1c8113e15d2cd011af9bad6cc14cd70b56d9fb3d4e89217b621edd09288c8067  pi/stimulus_schedule.thermal_rehearsal_mem.json
ed02047f116465d4462488a90744f184c42cd8b1e63febdf794161de67fdad83  notes/PI_THERMAL_RULES_2026-10-31.md
'@
foreach ($line in ($sums -split "`r?`n")) {
  if (-not $line.Trim()) { continue }
  $want, $path = $line -split '  ', 2
  $got = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLower()
  '{0}  {1}' -f $(if ($got -eq $want) { 'OK  ' } else { 'FAIL' }), $path
}
```

What you should see: nine lines, each starting `OK`, one per file. Not tested on this Pi (the laptop side; this block was run on the laptop when the runbook was written). Any `FAIL` means the file on the laptop is not the one this runbook was written for: stop.

## 3. One network, the firewall rule, the token

**3.1 One network only: the phone hotspot.** Turn on the hotspot. Connect the laptop's Wi-Fi to it. Unplug any Ethernet cable and turn any VPN off. Power on the Pi and wait about a minute. The Pi's Wi-Fi configuration was not recorded; this runbook cannot tell you how it joins.

```powershell
ipconfig
```

What you should see: one adapter, the laptop's Wi-Fi, with an `IPv4 Address`; note it as `<LAPTOP_IP>` (it can change whenever you reconnect, so read it again each sitting). Every other adapter says `Media disconnected`, or is not listed. Not tested on this Pi.

```powershell
ping -4 <PI_HOST>
```

What you should see: replies, with the address of the Pi; note the IPv4 address as `<PI_IP>`. As in the bring-up runbook, section 2; not re-tested here. Use the IPv4 address: the firewall rule and the receiver use IPv4. Some phone hotspots stop devices from talking to each other ("client isolation"); that is **not verified** for your phone, and it is the first suspect if the sender cannot reach the receiver (section 11).

**3.2 The firewall rule (W2, Administrator).** First look at what exists.

```powershell
Get-NetFirewallRule -DisplayName "pi-*" | Format-Table DisplayName, Enabled, Direction, Action
```

What you should see: nothing, or the rule of an earlier sitting. A leftover rule was meant to be removed at the end of that sitting; it may carry an old `<PI_IP>`. Remove it with the command of section 10 (using its name) before you go on. Not tested on this Pi.

```powershell
New-NetFirewallRule -DisplayName "pi-thermal-session" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -RemoteAddress <PI_IP> -Profile Any
```

What you should see: a block of properties for the new rule, with `Enabled : True` and `RemoteAddress : <PI_IP>`. Only the Pi's address can reach port 8765. If the Pi or the laptop reconnects and gets a new address, remove the rule and make it again (section 11). Not tested on this Pi.

**3.3 The token of this sitting (W1, repo folder).**

```powershell
venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

What you should see: one line of 43 characters (letters, digits, `-`, `_`). Copy it. This is `<TOKEN>`. Not tested on this Pi.

```powershell
$env:PI_SHARED_TOKEN = Read-Host "Paste the token"
```

What you should see: the prompt `Paste the token:`; paste `<TOKEN>` and press Enter; nothing is echoed back. The variable exists only in W1 (the receiver window). Not tested on this Pi.

## 4. Copy the files to the Pi, and check them there

**4.1 Check the hashes on the laptop first** (section 2, block in W3). Only if all nine are `OK`:

```powershell
ssh <PI_USER>@<PI_HOST> "mkdir -p ~/digi-twin/pi ~/digi-twin/twin"
```

What you should see: the first connection asks you to type `yes` to trust the Pi; then a password prompt or a key login (as in the bring-up); then the prompt returns with no output. Seen in the bring-up runbook, section 5.

```powershell
scp pi/stimulus.py pi/pi_sender.py pi/stimulus_schedule.thermal_cpu.json pi/stimulus_schedule.thermal_mem.json pi/stimulus_schedule.thermal_rehearsal_cpu.json pi/stimulus_schedule.thermal_rehearsal_mem.json <PI_USER>@<PI_HOST>:~/digi-twin/pi/
```

What you should see: six lines, one per file, each ending `100%`. Not tested on this Pi. `scp` overwrites without asking: that is what you want here, because the hash check on the Pi decides what is there.

```powershell
scp twin/__init__.py twin/pi_protocol.py <PI_USER>@<PI_HOST>:~/digi-twin/twin/
```

What you should see: two lines, each ending `100%`. Not tested on this Pi. Nothing else is copied: not the rules note, not a log, not `.git`, not an editor's file.

**4.2 Check the hashes on the Pi.** Open the look window **L**.

```powershell
ssh <PI_USER>@<PI_HOST>
```

What you should see: the Pi's prompt. Seen in the bring-up runbook, section 6.

```bash
cd ~/digi-twin
set -o noclobber
cat > SHA256SUMS_thermal.txt <<'EOF'
78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8  pi/stimulus.py
7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee  pi/pi_sender.py
813e885c2d0d65cbd82b646f08fae3f46985fa127f821f6546f42caaa10b7f67  twin/__init__.py
3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c  twin/pi_protocol.py
39c805a6e404930771f52cec09b6dad7fce04891460a645da80cf72a24d9341e  pi/stimulus_schedule.thermal_cpu.json
3cc12f1649380921c05dc25d5354e22ed034fe945c8e0f122e59b8364a09a376  pi/stimulus_schedule.thermal_mem.json
c46d0e0d1cbd1ef0cbac56a5f3970cd172ad47971327914ed1be2c8ef7ef670e  pi/stimulus_schedule.thermal_rehearsal_cpu.json
1c8113e15d2cd011af9bad6cc14cd70b56d9fb3d4e89217b621edd09288c8067  pi/stimulus_schedule.thermal_rehearsal_mem.json
EOF
sha256sum -c SHA256SUMS_thermal.txt
```

What you should see: eight lines `pi/stimulus.py: OK` and so on, and no `FAILED` and no `WARNING`. Not tested on this Pi (`sha256sum` is a standard tool; it was not used on this Pi before). `set -o noclobber` makes the shell refuse to overwrite a file with `>`; if `cat` says `cannot overwrite existing file`, the sums file is already there from an earlier try, which is fine, and you run only the last line. If anything is `FAILED`: do not start anything; copy that file again (4.1) and re-check.

## 5. Checks on the Pi (window L)

**5.1 One network on the Pi.**

```bash
ip -4 -br addr
```

What you should see: the loopback line and one Wi-Fi line with an IPv4 address (that is `<PI_IP>`). No second network interface with an address. Not tested on this Pi; the name of the Wi-Fi interface was not recorded.

**5.2 The helper that reads the stimulus logs** (create it once; it only reads).

```bash
cat > check_stimulus_logs.py <<'PY'
import json, sys

def load(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]

def num(x, fmt="%.2f"):
    return "None" if x is None else fmt % x

firsts = []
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
        print("  start: n_workers=%s n_cpus=%s pinned_cpus=%s total_s=%s max_temp_c=%s vmrss_kib_baseline=%s" % (
            s["n_workers"], s["n_cpus"], s["pinned_cpus"], s["total_s"], s["max_temp_c"], s["vmrss_kib_baseline"]))
    for e in ev:
        if e["type"] == "phase_end":
            line = "  %-16s %-11s wall_s=%s" % (e["name"], e["status"], num(e["wall_s"]))
            if e.get("achieved_total_percent") is not None:
                line += " achieved_total_percent=%s" % num(e["achieved_total_percent"])
            if e.get("mem_alloc_mib") is not None:
                line += " mem_alloc_mib=%s mem_alloc_wall_s=%s vmrss_kib_mid=%s" % (
                    e["mem_alloc_mib"], num(e["mem_alloc_wall_s"]), e["vmrss_kib_mid"])
            print(line)
        elif e["type"] in ("warning", "phase_refused"):
            print("  !! %s: %s" % (e["type"], e.get("message") or e.get("reason")))
    phase_starts = [e for e in ev if e["type"] == "phase_start"]
    firsts.append(phase_starts[0] if phase_starts else None)
if len(firsts) == 2 and all(firsts):
    gap = (firsts[1]["t_epoch_ms"] - firsts[0]["t_epoch_ms"]) / 1000.0
    print("start gap, first phase_start of the second file minus the first file: %.3f s" % gap)
PY
```

What you should see: the prompt returns with no output. Not tested on this Pi: the helper was run, when this runbook was written, on logs that the project's own stimulus code wrote on a fake Pi (a test does it), and never on a log from the real Pi. It reads event names and fields from `pi/stimulus.py` (docstring, "EVENT LOG"). Use it as `python3 check_stimulus_logs.py <first log> <second log>`, first the CPU log, then the memory log.

**5.3 The state of the Pi.** Run this block with `TAG=before_rehearsal` now, `TAG=before_real` in section 7, and `TAG=after_real` in section 8. With `noclobber` on, a tag that already exists is refused; use a new tag (for example `before_real_2`), never delete.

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

What you should see: six lines, in this order: the date (`2026-10-31T17:05:12Z`, the Pi's clock in UTC, the value will differ); `throttled=0x0`; `temp_c 48.312`; `MemTotal:  <n> kB`; `MemAvailable:  <n> kB`; `System clock synchronized: yes`. Seen: the `throttled=0x0` format (spec section 11, verified on the device), the temperature file as the source the sender and the stimulus read (a run-1 idle start was 47.774 to 49.388 C, rules section 10) and `timedatectl -> True` as the sender saw it (`notes/PI_SESSION1_RESULTS_2026-10-27.md`). Not tested on this Pi: `vcgencmd` as called here, and `timedatectl` through `grep`.

Judge it like this. **Throttled:** `0x0` is expected. A set under-voltage bit (`0x1` or `0x10000`) is a run problem under the rules (section 8); if you see one before the real session, stop, check the power supply and cable, reboot the Pi, and look again. Other bits are written down, not judged; the "has occurred" bits (`0x10000` and up) stay set until the Pi reboots (spec section 11). **Temperature:** write it down; the rules fix no limit for it. The operational start criterion of section 7, step 1 uses it (it is not a scoring rule). **Clock:** `System clock synchronized: yes` is required before the real session. If it says `no`, wait two or three minutes (the hotspot must give the Pi internet) and read it again; if it stays `no`, do not start: the three logs share the Pi's clock, and a clock step in the middle of the run distorts every time axis (`notes/PI_ACCURACY_PROTOCOL_2026-10-13.md`, section 7, note under step 5).

**5.4 Memory: at least 600 MiB must be available before the 400 MiB holds.** 600 MiB is the 400 MiB request plus the 200 MiB reserve the stimulus keeps (`pi/stimulus.py` `mem_verdict`, `:211-219`).

```bash
python3 -c "import re; kib = int(re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read()).group(1)); print(kib, 'KiB =', round(kib / 1024, 1), 'MiB:', 'OK, at least 600 MiB' if kib >= 600 * 1024 else 'TOO LOW, under 600 MiB')"
```

What you should see: `<n> KiB = <n> MiB: OK, at least 600 MiB`. Seen: the lowest MemAvailable in run 1 was 714868 KiB (698.1 MiB; rules section 3), so a Pi in the same state should show about 700 MiB or more. Not tested on this Pi: the one-liner itself. The sender needs a few MiB on top. If it says `TOO LOW`: (1) list what holds memory, `ps -eo pid,rss,args --sort=-rss | head -n 8` (standard tool, not tested on this Pi), and look for a stimulus, a sender or a logger left over from an earlier sitting; (2) end only your own leftovers, with `kill <pid>` (a plain `kill` is SIGTERM, which the stimulus handles; the sender does not handle it and just stops); (3) if nothing explains it, `sudo reboot`, wait a minute, log in again and re-run 5.3 and 5.4; (4) if it is still under 600 MiB, **do not start**: the memory instance refuses to start (`REFUSED`, exit 3, no log file; `:444-455`, `:623-626`), or, if memory falls later, stops at that hold with `phase_refused` (`:484-490`); either way the CPU instance goes on alone and the session is half-aligned (rules section 4). Write down the value and stop. The code checks again just before each memory hold (`:484-490`), so a value just above 600 MiB is not a promise; this is read from the code, not tested.

**5.5 The plan of both real schedules, ON THE PI.** The laptop cannot do this check: it prints "unavailable here" for memory.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_cpu.json --print-plan
```

What you should see: `stimulus plan (no shuffle): 29 phases`, then 29 numbered lines, then `total 6360 s (106.0 min); hard cap 7200 s`. CPU lines read `cpu  25 % per worker, 4 workers (= 25 % of total capacity only if the machine has 4 cpus; this machine has 4 cpus)`; check that the Pi says 4. Idle lines are plain `idle`. The format was printed on the laptop when this runbook was written (it says 12 cpus there). On the Pi: Read from the code, not tested; the Pi's cpu count of 4 was seen in session 1 (`pinned_cpus [0, 1, 2, 3]`). The command exits 0 and starts nothing and writes nothing.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_mem.json --print-plan
```

What you should see: the same first and last lines (29 phases, total 6360 s). Every `mem` line (200 and 400 MiB) ends `[memory check against MemAvailable now: ok]`. There must be no `WOULD BE REFUSED` anywhere. Read from the code, not tested on the Pi (on the laptop the check says "unavailable here"). A `WOULD BE REFUSED` line means MemAvailable is too low now: go back to 5.4.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_rehearsal_cpu.json --print-plan && python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_rehearsal_mem.json --print-plan
```

What you should see: two plans of 3 phases each (`x00_c0_m0` idle 30 s; `x01_c25_m100` 45 s, `cpu  25 %` in the first and `mem  100 MiB ... ok` in the second; `rest_x01` idle 45 s), each ending `total 120 s (2.0 min); hard cap 7200 s`. Read from the code, not tested on the Pi.

## 6. The rehearsal (about 15 minutes)

The rehearsal runs the two small schedules, `x00_c0_m0` 30 s idle, `x01_c25_m100` 45 s with the CPU at 25 % and 100 MiB held, `rest_x01` 45 s idle. It checks only that two instances start, log, finish and stop cleanly. **Its data are never used for any result.** The sender is NOT running during the rehearsal, so that no rehearsal reading enters the receiver log of the real session. The receiver is not started yet either.

Open **C** and **M** (two more `ssh` windows, as in 4.2) and in each window run `cd ~/digi-twin`. Put the C and M windows side by side so that one click moves you from one to the other.

**Run 1: to the end.** Type the command of window M first and do not press Enter. Start the stopwatch when you press Enter in C; then press Enter in M at once. The target gap is 3 s or less; the limit in the rules is 15 s.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_rehearsal_cpu.json --out stimulus_rehearsal_cpu_1.jsonl
```

What you should see (window C): nothing for about 120 s, then `stimulus finished: completed (log stimulus_rehearsal_cpu_1.jsonl)`, and the prompt. The stimulus prints nothing while it runs (`pi/stimulus.py:656`). Read from the code, not tested with two instances. If it prints `REFUSED` (exit 3, no file is created) or `ERROR the output file exists` (exit 2), see section 11.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_rehearsal_mem.json --out stimulus_rehearsal_mem_1.jsonl
```

What you should see (window M): the same, ending `stimulus finished: completed (log stimulus_rehearsal_mem_1.jsonl)`, a fraction of a second to a few seconds after window C. Read from the code, not tested.

While both run (between 40 s and 70 s on the stopwatch, in window L), look once at the processes:

```bash
ps -eo pid,ni,psr,pcpu,args | grep "[s]timulus.py"
```

What you should see: six lines: the CPU instance as a parent and four workers (the workers with `NI` 10 and `PSR` 0, 1, 2 and 3), and the memory instance as one process (`NI` 0). Seen: for one instance, workers niced +10 on different cores (`notes/PI_SESSION1_RESULTS_2026-10-27.md`, the line "niced +10 and on different cores"). Read from the code, not tested: six lines with two instances together. `pcpu` of `ps` is an average over the process's life, so do not read it as the load. Write down what you see; it is not a go/no-go item.

After both windows show their `finished` line, in each window:

```bash
echo $?
```

What you should see: `0` in both windows (the code returns 0 for `completed`, 1 for a stop, 2 for a bad argument or an existing output file, 3 for a refusal; `pi/stimulus.py` docstring). Read from the code, not tested.

```bash
python3 check_stimulus_logs.py stimulus_rehearsal_cpu_1.jsonl stimulus_rehearsal_mem_1.jsonl
```

What you should see, for each file: `events: end=1 phase_end=3 phase_start=3 start=1`; `end: completed, phases_completed=3`; the CPU file `n_workers=4 ... pinned_cpus=[0, 1, 2, 3]` and the memory file `n_workers=0 ... pinned_cpus=None`; three phases `completed`, the middle one with `wall_s` near 45; in the CPU file `achieved_total_percent` near 25 for `x01_c25_m100`; in the memory file `mem_alloc_mib=100` and a `vmrss_kib_mid` about 100 MiB (about 102400 KiB) above the `vmrss_kib_baseline` of its start line; no `!!` line; at the end `start gap ... : <s> s`, from 0 up to 3. Read from the code, not tested on the Pi (the reading of a real log has not been done). `max_temp_c=80.0` is printed in the memory file too although only the CPU instance has a guard (rules section 4).

```bash
pgrep -af stimulus.py; echo "pgrep exit $?"
```

What you should see: no process line and `pgrep exit 1`. A line here is a leftover instance or worker: see section 11. Not tested on this Pi (`pgrep` is a standard tool); that the workers end with their parent is read from the code (`worker_should_exit`, `:258-259`).

**Run 2: stopped with Ctrl+C.** This practises the stop of section 8. New `--out` names, because a log is never overwritten. Same method: type M first, Enter in C, then Enter in M.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_rehearsal_cpu.json --out stimulus_rehearsal_cpu_2.jsonl
```

What you should see: nothing until you act. Between 45 s and 60 s on the stopwatch (the hold started at 30 s and is 45 s long), press Ctrl+C **once** in window C, then once in window M. Do not press it twice: a second signal forces nothing (`pi/stimulus.py` docstring), it only makes you wonder. Within a second or so each window prints `stimulus finished: SIGINT (log ...)` and the prompt returns. Read from the code, not tested.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_rehearsal_mem.json --out stimulus_rehearsal_mem_2.jsonl
```

What you should see: the same in window M. A signal that arrives while memory is being allocated waits for the allocation to finish (about 0.2 s for 100 MiB in run 1; 0.55 s for 300 MiB); not a problem at 45 s. Read from the code, not tested.

```bash
echo $?; python3 check_stimulus_logs.py stimulus_rehearsal_cpu_2.jsonl stimulus_rehearsal_mem_2.jsonl; pgrep -af stimulus.py; echo "pgrep exit $?"
```

What you should see: `1` (stopped early); then for each file `end: SIGINT, phases_completed=1`, two `phase_end` lines (`x00_c0_m0 completed`, `x01_c25_m100 interrupted`), no `rest_x01`; the memory file's `vmrss_kib_mid` can be `None` if you stopped before the middle of the hold (22 s after its start); then no process line and `pgrep exit 1`. Read from the code, not tested.

**Go / no-go.** **Go** only if all of this is true. Otherwise **no-go**: write down what happened, change nothing on the Pi, and take the files and the screen text to the next session of work (the fix is made on the laptop, the files are hashed again, section 2 is redone).

| # | condition | where you read it |
|---|---|---|
| 1 | both instances of run 1 started, each log has `start` and `end` | `check_stimulus_logs.py` |
| 2 | run 1: both `end: completed, phases_completed=3`, all three phases `completed`, exit code 0 | helper, `echo $?` |
| 3 | start gap of each run from 0 to 15 s (3 s or less wanted); a gap you cannot get under 15 s in two tries means the method must change before the real session | helper, last line |
| 4 | the CPU log shows 4 workers pinned to 4 different cores; the memory log shows 0 workers and `mem_alloc_mib=100` | helper |
| 5 | no `!!` line (no warning, no refused phase) in either run | helper |
| 6 | run 2: both `end: SIGINT`, the hold `interrupted`, the prompt came back, exit code 1 | helper, `echo $?` |
| 7 | after each run, `pgrep` finds nothing | `pgrep` |
| 8 | you can do the stop (one Ctrl+C per window) without a second press and without hunting for the window | you |

After the rehearsal, wait before the real session so that the Pi cools. The rehearsal CPU hold is 25 % for 45 s, so the effect is small, but the starting temperature is a condition of the real session. Wait ten minutes (a runbook step, not a rule), then go to step 1 of section 7: it reads the temperature and applies the operational start criterion (start when `temp_c` is 52.0 C or lower; if it is higher, re-read every 5 minutes for up to 20 minutes; then start anyway).

## 7. The real session

The real session is 6360 s (106.0 min). Its nominal timeline, in minutes after you press Enter in window C (from the rules, section 3; the table below is compared with the schedule file by a test):

| time | phase | what starts |
|---|---|---|
| 0:00 | h00_c0_m0 | the 300 s idle start (both instances idle) |
| 5:00 | h01_c0_m200 | the first hold with memory (200 MiB), CPU idle |
| 19:00 | h03_c25_m0 | the first CPU hold (25 %) |
| 82:00 | h12_c100_m0 | 100 % CPU, no memory; the last training hold |
| 89:00 | h13_c100_m200 | 100 % CPU, 200 MiB; the test region begins |
| 96:00 | h14_c100_m400 | 100 % CPU, 400 MiB: the hottest hold |
| 101:00 | rest_h14 | the final rest of 300 s |
| 106:00 | end | the CPU instance ends; the memory instance ends a few seconds later |

The memory instance drifts later by the allocation time of each memory hold, about 5.5 s over the session, on top of the start gap (rules section 4; read from the code, not tested).

**Step 1. The state of the Pi.** In window L run 5.3 with `TAG=before_real`, and 5.4. Go only if the clock is synchronized, MemAvailable is at least 600 MiB, no under-voltage bit is set, and you have written down the temperature. Then apply the **operational start criterion** (a runbook step and not a scoring rule: it removes nothing from the analysis and the scorer does not read it): start the real session when `temp_c` is 52.0 C or lower. If it is higher, re-read every 5 minutes for up to 20 minutes after the first read (run 5.3 again with a new tag each time: `before_real_2`, `before_real_3`, and so on; the last read is the one that counts), and start as soon as a read is 52.0 C or lower. If it is still higher after 20 minutes, start anyway and write the temperature down. Why 52.0 C: the idle start of run 1 ranged 47.774 to 49.388 C and that run ended at 50.464 C, still not back (rules, section 10); 52.0 C is 1.536 C, about three sensor steps (0.538 C each), above that end value; a warmer start brings the 80 C stop closer. It is a limit decided before the session, from one run on one Pi; nothing says that 52.0 C is the right one.

**Step 2. The receiver, live (W1, repo folder, token set in 3.3).** "Live" means no `--dry-run`: it needs the Ditto stack and port-forwards (bring-up runbook section 8, step 1). Use `--dry-run` only if Ditto cannot be reached when you are about to start the receiver: decide before step 2 and never during the session, and if you use it write "not live" in your notes (section 12). The sample records in the run log are the same except for the `ditto` field (read from the code, `handle_telemetry`, `:203-247`). Start, stop or change nothing in the cluster beyond the documented bring-up.

```powershell
venv\Scripts\python.exe twin\pi_receiver.py --bind <LAPTOP_IP>
```

What you should see: `Listening on <LAPTOP_IP>:8765  thing=<namespace>:pi_0  live Ditto PATCH  run log: ...\notes\_pi_runs\receiver_<time>.jsonl`. Write down the run log's file name: it is the receiver log of the session. If Ditto is not reachable, the receiver prints `WARN Ditto PATCH failed` for each sample and keeps logging every sample (read from the code, `:249-256`; the sample record is written whatever Ditto answers). Seen in the bring-up runbook, section 5, for the first line.

**Step 3. The sender (window S).** Open an `ssh` window S, then:

```bash
cd ~/digi-twin
set -o noclobber
```

What you should see: no output. Not tested on this Pi. If a sender log of an earlier try is already there, the next step refuses to overwrite it (see section 11).

```bash
read -s -p "Paste the token: " PI_SHARED_TOKEN; export PI_SHARED_TOKEN; echo
```

What you should see: `Paste the token:`; paste `<TOKEN>`, press Enter; nothing is echoed; the prompt returns. This is a line of its own because pasting several lines would feed the next line to `read`. Seen in the bring-up runbook, section 6.

```bash
python3 pi/pi_sender.py --receiver http://<LAPTOP_IP>:8765 > sender_thermal_stdout.log 2> sender_thermal_stderr.log
```

What you should see in window S: nothing; the prompt does not return (the sender runs until Ctrl+C). On the laptop (W1), a line every 3 s: `seq=<n> applied ditto=ok features=<n>` (`ditto=disabled` with `--dry-run`), and `POST /v1/probe -> 200` lines at the start. Seen in the bring-up runbook, section 6, for the receiver lines; the redirections follow session 1 (`sender_session1.log` held the stderr). Keep this window open and untouched for the whole session: closing it, or losing the connection, stops the sender (section 8).

**Step 4. The sender's start clock check (window L).**

```bash
cat sender_thermal_stderr.log
```

What you should see: exactly one line, `ntp check (start): adjtimex rc=0 status=0x2001 maxerror_us=<n> -> True; timedatectl -> True`, and no `WARN` line. Seen: that line in session 1 (`notes/PI_SESSION1_RESULTS_2026-10-27.md`, `status=0x2001 maxerror_us=113000 -> True; timedatectl -> True`). Go only if both verdicts are `True` (criterion B of session 1: the two answers agree; `None` fails). Wait at least 60 s after starting the sender before step 5 (rules, section 13).

**Step 5. Start the two instances.** In window M type the memory command first and press nothing; then in window C type the CPU command. Press Enter in C, start the stopwatch, press Enter in M at once. Target gap 3 s or less; the limit in the rules is 15 s. Write down the clock time of both Enters.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_cpu.json --out stimulus_thermal_cpu.jsonl
```

What you should see (window C): nothing for the whole session; the command prints only when it ends (section 8). Read from the code, not tested with two instances; the start of a single instance was seen in run 1 and in session 1.

```bash
python3 pi/stimulus.py --schedule pi/stimulus_schedule.thermal_mem.json --out stimulus_thermal_mem.jsonl
```

What you should see (window M): nothing for the whole session, in the same way. Read from the code, not tested with two instances.

**Step 6. Check the gap, at once (window L).** In the first minute, while both are still in the idle start:

```bash
python3 check_stimulus_logs.py stimulus_thermal_cpu.jsonl stimulus_thermal_mem.jsonl
```

What you should see: for each file `events: phase_start=1 start=1`, `end: NO END EVENT (still running, or killed)`, the CPU file `n_workers=4 ... pinned_cpus=[0, 1, 2, 3]`, the memory file `n_workers=0`, and the last line `start gap ... : <s> s`. Read from the code, not tested on the Pi. If the gap is above 15 s, or one of the files is missing, the session is misaligned: this is the one allowed restart. The restart is allowed once, only while nothing but the 300 s idle start has run (the first memory hold starts at 5:00; after that there is no restart), and only if the start gap is over 15 s or a log is missing. Press Ctrl+C once in each window, wait for the `finished` lines, and start both again with new `--out` names (`stimulus_thermal_cpu_2.jsonl` and `stimulus_thermal_mem_2.jsonl`; change the names in the commands and in section 9). Keep and report the aborted logs. If the gap is still over 15 s after that restart, do not restart again: let the session run and report it as misaligned (Q1 is still scored, Q2 is not; rules section 4, rule 4). This is a runbook procedure, not a rule: the rules note does not mention it and is unchanged. Because the restart gives the session new log names, the scorer is given the log names explicitly (`--stimulus-cpu` and `--stimulus-mem`), so the `_2` logs are used and the aborted logs are not. If both instances start with `REFUSED`, nothing was created (exit 3) and nothing had run: fix the cause (section 11) and start again with the same names; that is not the restart. If only one of them refuses, the other runs without a partner and a log is missing: that is the restart (stop the running one with one Ctrl+C, fix the cause, start both with the `_2` names).

**Step 7. While it runs (about 106 minutes).** Do nothing to the Pi. Watch W1: a line every 3 s. Keep the laptop awake; keep the phone on; do not click inside W1. Write down any disconnect, any pause of the receiver lines, the time and what you did. If the CPU instance reaches 80 C it stops by itself (section 8).

## 8. The end, a stop, and what to do when something breaks

**8.1 Normal end.** About 106 minutes after step 5, window C prints `stimulus finished: completed (log stimulus_thermal_cpu.jsonl)` and window M prints the same a few seconds later (`stimulus_thermal_mem.jsonl`). In each window run `echo $?`: `0`. Then start the stopwatch and let the sender and the receiver run **5 more minutes** (rules, section 13: until at least 5 minutes after the last phase of the longer instance). Then:

1. Window S: press Ctrl+C **once**, and wait until the prompt returns. The sender writes its end check after an interrupt and not after `SIGTERM` (`pi/pi_sender.py:468`, `:652`), so use Ctrl+C and nothing else.
2. Window L: `cat sender_thermal_stderr.log` and `tail -n 1 sender_thermal_stdout.log`.
3. Laptop W1: press Ctrl+C once; the receiver prints `stopping`.
4. Window L: run 5.3 with `TAG=after_real`.
5. Window L: `python3 check_stimulus_logs.py stimulus_thermal_cpu.jsonl stimulus_thermal_mem.jsonl`.

What you should see: in `sender_thermal_stderr.log` two lines, `ntp check (start): ...` and `ntp check (end): adjtimex rc=0 status=0x2001 maxerror_us=<n> -> True; timedatectl -> True`, with no `WARN` line; the last line of the stdout log, `<HH:MM:SSZ> done: <n> sent ok, <m> failed` (copy it into your notes). In the state file, `throttled=...` and the temperature (write both down; judge the throttled value as in 5.3). The check script: each file `events: end=1 phase_end=29 phase_start=29 start=1` and `end: completed, phases_completed=29`; 29 `phase_end` lines, all `completed`; for the CPU file `achieved_total_percent` per phase; for the memory file `mem_alloc_wall_s` and `vmrss_kib_mid` of each memory hold; the last line is the start gap again. Seen: the sender's two clock lines and its `done:` line in the format of run 1 and session 1. Read from the code, not tested: everything about two instances. The `ntp check (end)` line is the end clock check; if it is missing, the sender was not stopped by Ctrl+C.

**8.2 You decide to stop early.** One Ctrl+C in window C, then one in window M, then wait for each `stimulus finished: SIGINT` line. Only then stop the sender and the receiver as in 8.1 (after the 5 minutes). A second Ctrl+C does nothing useful. The partial session is reported as it is; it is not restarted.

**8.3 The CPU instance stops on 80 C.** Window C prints `stimulus finished: thermal-limit (log ...)` and the exit code is 1 (`pi/stimulus.py:470-479`, `:551`, `:657`). The memory instance does **not** notice and goes on (it has no guard; `:452`, `:511`). Do this: (1) press Ctrl+C once in window M, and wait for its `finished` line; (2) write down the clock time and the temperature; (3) leave the sender and the receiver running for 5 more minutes, because the fall in temperature is part of the record; (4) stop them as in 8.1; (5) do not restart anything and do not re-run a hold: the rules report a partial session as it is (rules section 7, A2); (6) leave the Pi powered, idle, and unmoved until it has cooled; do not shut it down at once. All of this is read from the code, not tested; the 80 C stop itself has never fired on this Pi.

**8.4 The SSH session drops.** A dropped `ssh` window sends `SIGHUP` to what runs in it. Read from the code, not tested:
- A **stimulus window** (C or M): the stimulus handles `SIGHUP`, stops its workers, frees the memory and writes `end` with reason `SIGHUP` (`:30-31`, `:645-646`; a signal during a large memory allocation waits for it to finish). The other instance goes on. Reconnect with a new `ssh` window only to look (`tail -n 3 stimulus_thermal_cpu.jsonl`, `check_stimulus_logs.py`). Then press Ctrl+C in the window of the other instance (rules, section 13: if one instance stops, stop the other), keep the sender and the receiver running 5 more minutes, and stop them as in 8.1. Do not restart the lost instance.
- The **sender window** (S): the sender has no signal handler in its code, so `SIGHUP` ends it at once; it writes no `ntp check (end)` line and no `done:` line. You see it on the laptop: the receiver lines stop. Decided by the student on 2026-10-31: do not restart the sender (a restart makes a new session with its own sequence numbers and leaves a gap, and the rules do not say how that is scored). Press Ctrl+C once in C and then once in M, wait for each end event, and report an incomplete session.
- `nohup` would not protect a stimulus instance (it handles `SIGHUP` itself); it would protect the sender, but this runbook does not use it.

**8.5 The laptop sleeps.** The receiver stops accepting, and the sender prints a `send failed` warning for each sample into `sender_thermal_stderr.log` and keeps measuring; it does not queue the missed samples, so those readings are lost (`pi/pi_sender.py:509-511`, `:475-496`; read from the code, not tested). The stimulus does not depend on the laptop and goes on. Wake the laptop (press a key; do not click in W1). Check that the `seq=<n> applied` lines resume. If they do, write down the start and end times of the gap; the rules report a gap over 10 s as a run problem (rules section 8) and nothing is restarted. If they do not resume, the hotspot probably gave the laptop or the Pi a new address: see section 11; a new sender target needs a sender restart, so treat it as the sender-window case of 8.4.

## 9. Copy the logs back

Do this only when everything has stopped (section 8). In window L first, the hash of each file on the Pi:

```bash
sha256sum stimulus_thermal_cpu.jsonl stimulus_thermal_mem.jsonl sender_thermal_stdout.log sender_thermal_stderr.log pi_state_before_real.txt pi_state_after_real.txt stimulus_rehearsal_cpu_1.jsonl stimulus_rehearsal_mem_1.jsonl stimulus_rehearsal_cpu_2.jsonl stimulus_rehearsal_mem_2.jsonl pi_state_before_rehearsal.txt
```

What you should see: eleven lines `<64 hex digits>  <file name>`. Copy them (select, copy). If you restarted in step 6 of section 7, add the `_2` files; the aborted first-attempt logs are copied and kept as well, are reported, and are never given to the scorer (it is run with `--stimulus-cpu stimulus_thermal_cpu_2.jsonl --stimulus-mem stimulus_thermal_mem_2.jsonl`). If you re-read the temperature in step 1, add the extra `pi_state_before_real_<n>.txt` files. Not tested on this Pi.

On the laptop (W3, repo folder), check that no target name exists, then copy:

```powershell
$names = 'stimulus_thermal_cpu.jsonl','stimulus_thermal_mem.jsonl','sender_thermal_stdout.log','sender_thermal_stderr.log','pi_state_before_real.txt','pi_state_after_real.txt','stimulus_rehearsal_cpu_1.jsonl','stimulus_rehearsal_mem_1.jsonl','stimulus_rehearsal_cpu_2.jsonl','stimulus_rehearsal_mem_2.jsonl','pi_state_before_rehearsal.txt'
foreach ($n in $names) { if (Test-Path "notes\_pi_runs\${n}") { "EXISTS, do not copy over: $n" } }
```

What you should see: nothing printed. A line `EXISTS` means a name is taken: stop and ask; `scp` would overwrite it silently. Not tested on this Pi.

```powershell
foreach ($n in $names) { scp "<PI_USER>@<PI_HOST>:~/digi-twin/${n}" "notes\_pi_runs\${n}" }
```

What you should see: eleven `100%` lines. The receiver log of the session is already in `notes\_pi_runs\` (the name you wrote down in section 7, step 2). The files named `rehearsal` are kept only as evidence of the go decision; they are never analysed. Not tested on this Pi.

Check the copies against the Pi's hashes. Paste the eleven lines you copied into the here-string between the markers, replacing the placeholder line:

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

What you should see: eleven lines starting `OK`. A `FAIL` means a copy differs from the original: copy that file again into a new name. Not tested on this Pi.

Last, mark the copies read-only and then leave them alone:

```powershell
foreach ($n in $names) { Set-ItemProperty -LiteralPath "notes\_pi_runs\${n}" -Name IsReadOnly -Value $true }
```

What you should see: nothing printed. **Do not open, edit or save the copies in any program** (an editor or a viewer that re-saves changes the bytes and the hash); the analysis reads them. Also leave the receiver log of the session alone. Write the hashes of the real session's files in your notes. Not tested on this Pi.

## 10. Shutdown and clean-up

1. Window L: `sudo shutdown now`, then wait until the Pi's green light has stopped flickering before pulling the power (as in the bring-up runbook, section 9).

```bash
sudo shutdown now
```

What you should see: the `ssh` windows end with a closed-connection message, and later the Pi's green LED stops flickering. Seen in the bring-up runbook (section 9); not tested with this runbook.

2. Window S: the sender has ended (8.1); close all four `ssh` windows. Closing them also drops `PI_SHARED_TOKEN` on the Pi.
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

## 11. If it goes wrong

| You see | Likely cause (all read from the code, not tested, unless said) | What to do |
|---|---|---|
| `FAIL` or `FAILED` in a hash check | a file differs from the one this runbook was written for, or a copy was cut short | do not start; copy the file again (4.1) and re-check; if it stays, stop and write it down |
| `REFUSED ...` on the start of an instance, exit 3, no log file | a memory request does not fit (MemAvailable too low), or the temperature cannot be read (`:623-626`) | go back to 5.4; the same `--out` name can be used again, because no file was created |
| `ERROR the output file exists and will not be overwritten`, exit 2 | an `--out` name was used before (`:617-631`) | use the next number in the name (`_2`); never delete the old log |
| `phase_refused` in the memory log, memory instance ended with reason `refused` | MemAvailable fell below the need before that hold (`:484-490`) | press Ctrl+C in the CPU window (rules section 13), keep the sender and receiver 5 more minutes, report a half-aligned session |
| the CPU instance ended with `thermal-limit` | the Pi reached 80 C in a CPU hold | section 8.3 |
| start gap above 15 s | the second Enter was late | section 7, step 6 (restart only while idle) |
| `pgrep -af stimulus.py` shows a process after a stop | an instance or a worker is still there (workers exit with their parent, `:258-259`) | wait 5 s and look again; then `kill <pid of the lowest PID>` (SIGTERM); in the rehearsal only, `sudo reboot` is allowed; in the real session ask |
| sender: `send failed ... TimeoutError` or `ConnectionRefusedError`; nothing in W1 | wrong `<LAPTOP_IP>`, the firewall rule missing or made for another `<PI_IP>`, the receiver not running, the laptop asleep, or hotspot client isolation (as in the bring-up runbook, section 6) | in the real session see 8.5; before the real session fix the cause and start again from 7, step 3 |
| sender: `the receiver rejected the token (HTTP 401)` | the two tokens differ | redo 3.3 and the `read -s` step with the same text; before the real session only |
| receiver says `WARN Ditto PATCH failed` for every sample | the Ditto stack or port-forwards are not running | the samples are still logged; write it down; do not touch the cluster |
| the sender window closed or `ssh` dropped | `SIGHUP` ends the sender and the stimulus alike (the stimulus stops cleanly) | section 8.4 |
| `ntp check (start)` shows `False` or `None` | the clock is not synchronized, or `adjtimex` is unreadable | do not start the stimulus; wait, re-check 5.3; if it stays, no-go |
| the receiver window stops printing | the laptop slept, the hotspot dropped, or a click paused the window (Esc resumes it) | wake the laptop, press Esc once in W1, check the lines resume; write down the gap |
| `throttled` shows `0x1` or `0x10000` | under-voltage was detected (power supply or cable) | a run problem under the rules; before the session fix it and reboot; during the session write it down |
| the Pi cannot be reached by `ssh` at all | it lost the hotspot or hung | do not power-cycle during a run; write down the time; the stimulus and the sender keep going on their own if the Pi is up |

## 12. What to write down with the session

The conditions change the meaning of the numbers: network = phone hotspot; date and local time of both Enters; the stopwatch gap; `<time>` of the receiver log; the temperature and `throttled` before and after (the state files), and the temperature at the start with any re-reads of section 7, step 1 (and "started anyway" if it was still above 52.0 C); whether the receiver was live or run with `--dry-run` (write "not live" in that case); whether the one restart of section 7, step 6 was used and the names of the aborted logs; the room (door, window, fan, where the Pi lies, the case if any); the `done:` line of the sender; every disconnect, pause, warning and action with its time; the SHA-256 of every copied file; anything you had to change to make a step work. The rules note decides what is counted; this list only keeps the facts the files cannot hold.
