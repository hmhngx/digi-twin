# Live demo runbook for the Tuesday meeting, 2026-11-10, 4:30 PM (written 2026-11-08)

**Not run.** Written from the code and from the earlier runbooks (`notes/PI_BRINGUP_RUNBOOK_2026-10-11.md`, `notes/PI_APPS_SESSION_RUNBOOK_2026-11-08.md`, `notes/PI_THERMAL_SESSION_RUNBOOK_2026-10-31.md`). Every step that has not been tried on this Pi, on this laptop with the new tool, or on the office network is marked **[UNVERIFIED]**. Placeholders only: `<LAPTOP_IP>`, `<PI_IP>`, `<PI_USER>`, `<TOKEN>`, `<RECEIVER_LOG>`, `<PROFILES_JSON>`, `<APP>`. Windows used: **W1** PowerShell, repo folder, the receiver (the token lives only here); **W2** PowerShell as Administrator, firewall only; **W3** PowerShell, repo folder, the question tool; **S** an `ssh` window to the Pi, the sender.

## 0. What this demo is, and the promises

It shows two things: the Pi's CPU load, memory and temperature arriving at the laptop live, and `scripts/ask_pi_twin.py` answering "what if this program ran on the Pi now?" from the newest live reading and the frozen model v0. The tool says **CANNOT TELL** when the model has not seen the case. That is the honest answer, not a failure.

Say and show only what is true:

- Model v0 is **frozen, fitted on one run, not validated**. It levels off at 68.88 C at 100 % CPU, below temperatures the same run reached, so it under-predicts late in sustained high load.
- The future load is **assumed constant**. The memory line is separate and the memory is not used in the temperature formula.
- Do not say "validated", "will overheat" or "will not overheat". A verdict is what v0 predicts, nothing more.
- Anything shown from the Monday session is **recorded**, and you say so.

## 1. What to carry

- Laptop, charger; the repo folder (`venv` works, the three files `scripts/ask_pi_twin.py`, `notes/PI_MODEL_V0_FROZEN_2026-11-08.json`, `notes/PI_ASK_COVERAGE_2026-11-08.json` are there).
- The Pi with its own power supply and cable, the memory card in place, and the case as it was on Monday.
- The phone (it makes the hotspot) and its charger.
- On the laptop, copied from Monday (not only on the Pi): the Monday receiver log, `<PROFILES_JSON>` (the footprints file of the scorer) and the scorer's report. These are for the fallback in section 6.
- This runbook, printed.

## 2. Tuesday morning, at home: the dress rehearsal (about 25 minutes)

Do everything of sections 3 and 4 once at home, with the same hotspot, so that the office is the second time. Write down anything that surprised you. **[UNVERIFIED]** that the whole chain works with the new tool until this rehearsal has been done.

## 3. At the office: set up (about 10 minutes before the meeting)

**3.1 One network.** Phone hotspot on. Laptop Wi-Fi on the hotspot, no Ethernet, no VPN. Power on the Pi, wait about a minute.

```powershell
ipconfig
ping -4 <PI_HOST>
```

Read `<LAPTOP_IP>` and `<PI_IP>` again: **both can differ from Monday and from home** (apps runbook 4.1). Every `ssh` below uses `<PI_IP>`.

**3.2 The firewall rule must still exist (W2, Administrator).**

```powershell
Get-NetFirewallRule -DisplayName "pi-thermal-session" | Format-Table DisplayName, Enabled, Direction, Action
Get-NetFirewallRule -DisplayName "pi-thermal-session" | Get-NetFirewallAddressFilter | Format-Table RemoteAddress
```

You should see the rule, `Enabled True`, `Inbound`, `Allow`, and `RemoteAddress` equal to today's `<PI_IP>`. If the rule is missing, or its address is not `<PI_IP>`, remove it and make it again with the commands of the apps runbook (4.2 and section 11). **[UNVERIFIED]** that `Get-NetFirewallAddressFilter` prints the address as shown here on this laptop.

**3.3 The receiver (W1, token typed fresh, never stored).**

```powershell
$env:PI_SHARED_TOKEN = Read-Host "Paste the token"
venv\Scripts\python.exe twin\pi_receiver.py --bind <LAPTOP_IP> --dry-run
```

Use `<TOKEN>` from a fresh `venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"` (apps runbook 4.3); paste it, nothing is echoed. `--dry-run` writes nothing to Ditto and needs no cluster; the question tool only reads the receiver's log. Use the live mode (no `--dry-run`) only if the Ditto stack and port-forwards are up (bring-up runbook section 8, step 1) and you want the twin updated; decide before you start. It prints `Listening on ...  run log: ...\notes\_pi_runs\receiver_<time>.jsonl`: that file is `<RECEIVER_LOG>`. Write it down.

**3.4 The sender (window S).** The plain method of the apps runbook (step 3), with the longer keepalive:

```bash
ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=40 <PI_USER>@<PI_IP>
cd ~/digi-twin
read -s -p "Paste the token: " PI_SHARED_TOKEN; export PI_SHARED_TOKEN; echo
python3 pi/pi_sender.py --receiver http://<LAPTOP_IP>:8765 > sender_demo_stdout.log 2> sender_demo_stderr.log
```

The window does not return while the sender runs. **[UNVERIFIED]** that this works on the office hotspot. Do not use the detached start (`setsid`) unless its rehearsal in the apps runbook (7.5) passed.

**3.5 The lines must arrive.** In W1, a line about every 3 seconds: `seq=<n> applied ...`. If nothing arrives after 30 seconds, go to section 6. **Do not click inside W1** (selecting text in a PowerShell window pauses it and the lines stop).

**3.6 Start the question tool (W3).** The newest reading is the state; the tool asks again every 3 seconds.

```powershell
venv\Scripts\python.exe -I -B scripts\ask_pi_twin.py --model notes\PI_MODEL_V0_FROZEN_2026-11-08.json --receiver-log "<RECEIVER_LOG>" --total-mib 905 --app-cpu-pp 10 --app-mem-pp 1 --watch 3 --answer-log notes\_demo_answers_2026-11-10.jsonl
```

You should see an answer block every 3 seconds with `Inputs (newest sample ..., age 1.x s ...)`. The `notes\_demo_...` file is git-ignored and is the record of what was answered. `905` is the Pi's total memory in MiB (MemTotal 926764 kB, the 2026-10-11 capture); it is not in the receiver log. **[UNVERIFIED]** with a live feed.

## 4. The questions, one for each kind of answer

Press Ctrl+C in W3 between questions. Add `--app-cpu-pp`/`--app-mem-pp` for a program you describe in words, or use `--profiles <PROFILES_JSON> --app <APP>` for one measured on Monday.

| What to show | Command (after the common part of 3.6) | What you should see | What to say |
|---|---|---|---|
| **NO OVERHEATING PREDICTED** | a light program: `--app-cpu-pp 10 --app-mem-pp 1` | `TEMPERATURE: NO OVERHEATING PREDICTED (inside the range of the data)`, `MEMORY: FITS IN MEMORY` | "v0 expects the temperature to settle a few degrees up. That is inside what it has seen, with the load held constant." |
| **CANNOT TELL** | a heavy program for 5 minutes: `--app-cpu-pp 80 --app-mem-pp 6` | `TEMPERATURE: CANNOT TELL, reason: longer than any hold seen at this load` | "The model only saw 90-second holds at that load. It refuses to guess for 5 minutes." |
| **OVERHEATING PREDICTED** (the rule, not the Pi) | the same heavy program, `--horizon 60 --threshold 55` | `TEMPERATURE: OVERHEATING PREDICTED` | "I lowered the limit to 55 C only to show the rule firing. With the real 75 C limit, v0's plateau at 100 % CPU is 68.88 C, so v0 cannot reach it. That is a limit of v0, not a safe margin." |
| **MAY NOT FIT IN MEMORY** | `--app-cpu-pp 5 --app-mem-pp 80` | `MEMORY: MAY NOT FIT IN MEMORY (would leave less than 200 MiB)` as its own line | "Memory is judged on its own line and does not enter the temperature formula." |
| **STATE IS STALE** | add `--stale-after 1` | `STATE IS STALE (age n s): no verdict` | "If the feed is older than the limit, the tool gives no verdict. Here I set the limit to 1 second to show it; the normal limit is 9 seconds." |

The same heavy program with `--horizon 60` and the default limit gives NO OVERHEATING PREDICTED, because 60 s is inside the 90 s that was seen: show it once, it makes the point that **CANNOT TELL depends on duration**. **[UNVERIFIED]** that each line looks as written with a live feed; the wording is fixed by the tool and its tests, and the three examples in the tool's tests are synthetic.

## 5. What to say when the answer is CANNOT TELL

- Say what is missing: "v0 was fitted on one run on one Pi: loads held for 90 seconds and temperatures up to 70.9 C. This question is outside that."
- Say what would settle it, as a plan and not a result: measure that case on the Pi (a longer hold at that load, with the guard on) and refit as a new model v1.
- Do not turn it into "it is safe" or "it is dangerous". The tool has no opinion there, and neither should you.

## 6. If the live feed does not work: the recorded Monday session

If W1 shows no lines after 2 minutes (hotspot, firewall rule, token, Pi), stop trying and say so. Then show the **recorded** session. The Pi is not involved:

```powershell
venv\Scripts\python.exe -I -B scripts\ask_pi_twin.py --model notes\PI_MODEL_V0_FROZEN_2026-11-08.json --receiver-log "<MONDAY_RECEIVER_LOG>" --total-mib 905 --profiles <PROFILES_JSON> --app <APP> --stale-after 1000000000 --answer-log notes\_demo_answers_recorded_2026-11-10.jsonl
```

`--stale-after` is raised only so the tool accepts an old file; the printed `age` (days) is the proof that it is recorded. Say it out loud: "This is the recorded Monday session, not live." You may also show the scorer's report from Monday. **[UNVERIFIED]** until the Monday logs exist.

## 7. What NOT to do

- Do not click or select text inside W1 (the receiver window).
- Do not run `pi/stimulus.py` or `pi/run_apps.py` at the office: a load test heats the Pi in a room nobody has measured, and the session needs its own baseline.
- Do not edit any file during the meeting, and do not change the model JSON, the coverage file or a threshold to get a different answer (`--threshold 55` above is a demonstration that you announce, not a way to get a nicer result).
- Do not run `scripts/setup_pi_type.py --apply` or `scripts/phase5_mqtt_influx.py create-connection`.
- Do not paste the token into a file, a chat or a slide.

## 8. After the meeting

Ctrl+C in W3; Ctrl+C in window S (one press; the sender prints its last lines); Ctrl+C in W1; remove the firewall rule (apps runbook section 11); close W1 so the token variable disappears; hotspot off; do not commit `notes\_demo_answers_*.jsonl`.
