---
name: c64-closed-loop
description: The C64 Closed Loop - change the App, `c64 build`, `c64 test`, judge the Verdicts. Use when writing or changing a C64 App's code, writing a Scenario, or reading a failed build or Verdict.
---

# The Closed Loop

An App is verified by its Scenarios, not by a human. Every change goes round the loop until every Verdict is pass:

1. Change the code (`src/`, `c64.toml`, Assets) or a Scenario (`scenarios/`).
2. `c64 build`. Fix every error before going on (see [Build errors](#build-errors)).
3. `c64 test` (all Scenarios) or `c64 test <module>` / `c64 test <module>.<scenario_function>`.
4. Judge each Verdict line. A change is done when the Scenarios that prove it exist and pass, and every other Scenario still passes.

`c64 test` builds first, so step 2 is for reading build errors quickly. `c64 run` opens a VICE window for the developer; you cannot see it, so judge through Scenarios.

Before writing code that places graphics, music or interrupts, plan memory with the `c64-layout` skill. For 64tass syntax and its gotchas, read [reference/64tass.md](reference/64tass.md).

## Writing a Scenario

A Scenario is a function named `scenario_*` taking a `Session`, in any module in `scenarios/` (`[test] scenarios` in `c64.toml`). Files starting with `_` are helpers, importable by the Scenario modules. Its name is `<module>.<function>`.

```python
from c64 import Session, UP, FIRE

def scenario_ship_moves_up(s: Session):
    s.run_until("exec", "main_loop")          # reach the App's own code first
    y = s.read_byte("ship_y")
    s.joystick(UP)                            # held until the next joystick() call
    s.run_frames(10)
    s.joystick(0)
    assert s.read_byte("ship_y") < y, f"ship_y stayed {y}"
    s.assert_golden("ship_moved")             # see the c64-golden skill
```

Returning is pass, an `AssertionError` is fail (any other error too, such as a `KeyError` for an unknown label), and a `Timeout` (what it waited for never happened before the cycle limit, or the Scenario as a whole ran past its wall-clock limit of 120 s) is timeout. A timeout is never a pass, even if the Scenario catches it. Write an assertion message that says what was seen: it is the whole failure report.

The Session (`from c64 import Session, Timeout, UP, DOWN, LEFT, RIGHT, FIRE`):

| Call                                                            | Does                                                                                                                                                             |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `run_until(kind, where, until=None)`                            | Run until the CPU does `kind` (`"exec"`, `"load"`, `"store"`) at `where`. With `until`, a function of the Session, keep running past hits until it returns true. |
| `run_frames(n)`                                                 | Run until `n` new frames have begun; stops at raster line 0.                                                                                                     |
| `read(where, length=1)`, `read_byte(where)`, `read_word(where)` | Memory as the CPU sees it now; words are little-endian.                                                                                                          |
| `write(where, data)`                                            | Write `bytes` through the CPU's view.                                                                                                                            |
| `joystick(directions, port=2)`                                  | Hold `UP \| FIRE` etc. on port 1 or 2; `0` releases.                                                                                                             |
| `press_keys(text)`                                              | Put up to 10 keys in the KERNAL keyboard buffer; the App must read them with GETIN/CHRIN. `"\n"` is RETURN.                                                      |
| `screenshot(name)`, `snapshot(name)`                            | Save a PNG of a complete frame, or a VICE `.vsf` with the REU; returns the path.                                                                                 |
| `assert_golden(name)`                                           | Fail unless the screen matches `goldens/<name>.png` pixel for pixel.                                                                                             |

`where` is a label (`"score"`), a label plus offset (`"screen+40"`, `"table+0x10"`) or an int address.

Rules that bite:

- **Reach App code first.** Autostart takes about 5 million cycles; frames, input and screenshots mean nothing until `run_until("exec", <a label in your code>)` has returned.
- **Labels are exact strings from the VICE label file** (`build/<name>.lbl`): spelt as in the source, scoped ones joined by `:` (`"player:update"`). Constants (`name = value`) and Asset constants such as `ball_frames` are not in it; Asset address labels are.
- **Exec labels must be executed.** `run_until("exec", "data_table")` on data never returns; use `"load"`/`"store"` for data.
- **Each `run_until` hit stops the machine.** A wait on a hot address with an `until` that is rarely true is slow and gives up after `max_hits` (10 000) hits; wait on a rarer event instead.
- Scenarios run with a fixed seed and machine (`[machine]` in `c64.toml`), so a Verdict is reproducible. A slow start (big programs, loaders) may need `[test] cycle_limit` raised from 40 000 000.

## Reading a failure

`c64 test` prints one line per Scenario, `<verdict>  <module>.<function>: <reason>`, then `N of M Scenarios passed`, and exits non-zero unless all pass.

- **fail**: the reason is the assertion message, a Golden difference (`N pixels differ, the first at (x, y): ...`), or an error the Scenario raised, as `<type>: <message>` (`KeyError: "no symbol 'scroe'"` is a misspelt label); the remaining Scenarios still run.
- **timeout**: something waited for never happened: the label is never reached (wrong label, crash, infinite loop elsewhere) or the `until` condition never holds, or the Scenario ran past its wall-clock limit (many slow steps). Find out where the CPU is with the `c64-debugging` skill.
- **`c64: this App pins the c64 Toolkit vX ... but this c64 is vY`** before anything builds: the installed Toolkit is not the one `.c64-toolkit` pins (CI uses the pinned one). Install the pinned one with the command shown, or move the pin with `c64 upgrade`.
- **`c64: <scenario>: x64sc exited at once ...`** with no Verdict: the emulator itself died, so the output is VICE's, not the App's. A one-off startup crash under heavy parallel load happens; rerun once before investigating.

What the run left behind:

- `build/test/<module>.<function>.log`: VICE's own output for that run.
- `build/test/<module>.<function>/`: its screenshots, snapshots and the PNG compared with each Golden. Cleared at the start of the Scenario's next run.

Look at the screenshot PNGs (read them as images) whenever the screen is in question.

## Build errors

- **64tass errors** come through as `file:line:column: error: ...` with the source line; fix the source there.
- **Hardware Limit errors** name the Asset file, the frame or cell and the offending colours: fix the art or the group's mode/colours in `c64.toml`.
- **`Layout:` errors** name the regions, their addresses and the rule broken: see the `c64-layout` skill.
- `build/` is generated: Asset data and `build/assets/assets.asm` (every Asset label and constant, readable to check names) are rebuilt on every build. Never edit them.
