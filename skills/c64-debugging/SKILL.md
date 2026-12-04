---
name: c64-debugging
description: Diagnose a C64 App on the emulator - breakpoints and watchpoints on labels, memory and register dumps, raster-line stops, CPU history. Use when a Scenario fails or times out and the cause is not obvious, or when code misbehaves on the machine.
---

# Debugging on the emulator

Debug by experiment: write a throwaway Scenario that stops the machine where the question is, prints what it sees, and fails on purpose so you read the output. Each run is one hypothesis tested; change one thing between runs.

1. Write the question down as an observable: "is `update` ever reached?", "who writes `$d020`?", "what is A when `draw` starts?".
2. Put a probe Scenario in `scenarios/probe.py` (template below) and run `c64 test probe`. Its `print` output appears in the `c64 test` output.
3. Read the answer, form the next question, repeat until the cause is named by an observation, not a guess.
4. Fix, prove the fix with a real Scenario (`c64-closed-loop` skill), then delete `scenarios/probe.py`.

```python
from c64 import Session

def scenario_probe(s: Session):
    s.run_until("exec", "draw")                 # breakpoint on a label
    print(s.mon.cmd("r"))                       # registers, raster line, cycle count
    print(s.read(0x0400, 40).hex(" "))          # memory dump: first screen row
    assert False, "probe"                       # fail, so the run is reported
```

## Stopping the machine

The Session stops on labels (exact names from `build/<name>.lbl`), `"label+offset"` or addresses:

- **Breakpoint**: `s.run_until("exec", "update")`.
- **Watchpoint**: `s.run_until("store", "lives")` stops just after an instruction writes it (`"load"`: reads it). The new value is already in memory and the PC is the next instruction; `s.mon.cmd("chis 20")` ends with the culprit and shows the instructions that led to it.
- **Conditional**: `s.run_until("store", "lives", until=lambda s: s.read_byte("lives") == 0)` stops at the store that makes it 0.
- **Frame boundary**: `s.run_frames(n)` stops at raster line 0 of the nth new frame.
- **Any raster line**, through the raw monitor (the Session has no call for it):

  ```python
  import re
  reply = s.mon.cmd("break exec 0000 ffff if RL == $80")   # line 128; RL is the raster line
  number = re.search(r"BREAK: (\d+)", reply).group(1)
  print(s.mon.cmd("x"))                                     # runs until it stops: prints the stop
  s.mon.cmd(f"delete {number}")                             # always delete your checkpoints
  ```

A `run_until` that never stops ends the run as a timeout: the address is never reached. Move the stop earlier (the last label you know runs) and walk forward.

## The raw monitor: `s.mon.cmd(line)`

`s.mon.cmd` sends one VICE monitor command while the machine is stopped and returns its text. Verified useful commands:

| Command                         | Shows                                                                                                                  |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `r`                             | PC, A, X, Y, SP, `$00`/`$01`, flags `NV-BDIZC`, raster line (`LIN`) and cycle (`CYC`), and a cycle stopwatch           |
| `m 0400 0427`                   | memory in hex (addresses in hex, no `$`)                                                                               |
| `d 080d 0830`                   | disassembly                                                                                                            |
| `chis 20`                       | the last 20 instructions executed, with registers and cycle counts                                                     |
| `sc`                            | the text screen as characters                                                                                          |
| `io d000`, `io dc00`, `io dd00` | VIC-II state decoded (mode, screen and charset addresses, sprites), CIA 1, CIA 2                                       |
| `z`, `n`                        | step one instruction (`n` steps over a JSR)                                                                            |
| `ll "build/<name>.lbl"`         | load the App's labels into the monitor; then `.label` works in commands (`d .draw`, `break .draw`), but not `.label+1` |

Keep to these. Resuming is the Session's job: `x` only as in the raster recipe above, and delete every checkpoint you set, or later `run_until` calls stop at it.

## Common causes

- **Timeout at the first label**: the label is misspelt (names are exact strings, scoped ones `outer:inner`), the code never runs (a `.proc` nobody calls is not assembled), or the program crashed before it: stop at `start` and step.
- **Screen wrong, memory right**: VIC-II setup. `io d000` shows the screen and charset addresses and mode the VIC-II is really using; compare with the plan in `c64.toml` (`c64-layout` skill).
- **Works once, then breaks**: an interrupt handler not acknowledging (`$d019` for the VIC-II, reading `$dc0d` for CIA 1), clobbering registers, or zero page shared with the KERNAL or a music player (the Asset include lists a player's zero page).
- **Music silent once sound effects are added**: with `music` set on the sfx group, the player writes to a copy that only `sfx_update` sends to the SID; call it every frame after `<tune>_play`. Check with `s.run_until("exec", "sfx_update")`.
- **Timing**: a raster effect drifting or flickering. Count cycles with the `r` stopwatch at two stops, against [reference/6502-timing.md](reference/6502-timing.md).

For a register's meaning, use the hardware references: [VIC-II](../c64-layout/reference/vic-ii.md), [CIA](../c64-layout/reference/cia.md), [SID](../c64-layout/reference/sid.md), [KERNAL](../c64-layout/reference/kernal.md), [memory map](../c64-layout/reference/memory-map.md).

## For the developer: `c64 run`

`c64 run` boots the App in a VICE window with its labels loaded into the monitor (open it with Alt+H), so a developer can type `break .draw`, `r`, `m`, `x` by hand. You cannot drive that window; probe Scenarios are your monitor.
