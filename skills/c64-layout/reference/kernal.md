# KERNAL

The KERNAL ROM (`$e000-$ffff`, visible while `$01` bit 1 is set) is reached through the jump table at `$ff81-$fff3`. Its routines may change A, X and Y unless noted; the carry set on return means an error where one is possible.

## Screen and keyboard

| Address | Name   | Does                                                                                                                                      |
| ------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `$ffd2` | CHROUT | print the PETSCII character in A at the cursor (control codes too: `$93` clears the screen, `$0d` RETURN, `$05`/`$1c`/... set the colour) |
| `$ffe4` | GETIN  | A = the next key in the keyboard buffer, 0 if none; does not wait                                                                         |
| `$ffcf` | CHRIN  | read a line typed at the cursor (with editing, waits for RETURN), then one character per call in A                                        |
| `$fff0` | PLOT   | carry set: read the cursor into X (row) and Y (column); carry clear: move it there                                                        |
| `$ff9f` | SCNKEY | scan the keyboard into the buffer (the IRQ does it already)                                                                               |
| `$ff81` | SCINIT | initialise the screen editor and VIC-II, clear the screen                                                                                 |
| `$ffed` | SCREEN | X = 40 columns, Y = 25 rows                                                                                                               |

Not in the jump table but stable across C64 KERNALs: `$e544` clears the screen with the colour in `$0286`.

PETSCII is not screen codes: CHROUT takes PETSCII (letters `$41-$5a` show as upper case), screen RAM takes screen codes (`A` = `$01`, `@` = `$00`, space = `$20`). See [64tass.md](../../c64-closed-loop/reference/64tass.md) for writing either in source.

## Time

| Address | Name   | Does                                                                   |
| ------- | ------ | ---------------------------------------------------------------------- |
| `$ffde` | RDTIM  | read the jiffy clock (60 ticks a second): A low, X middle, Y high byte |
| `$ffdb` | SETTIM | set it from A, X, Y                                                    |
| `$ffea` | UDTIM  | advance it one tick (the IRQ calls it)                                 |
| `$ffe1` | STOP   | Z set if RUN/STOP is held                                              |

The clock lives at `$a0-$a2`, high byte first.

## Files and devices

| Address | Name   | Does                                                                                                                                                      |
| ------- | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `$ffba` | SETLFS | A = logical file, X = device (8 = first disk drive), Y = secondary address                                                                                |
| `$ffbd` | SETNAM | A = name length, X/Y = name address (low/high)                                                                                                            |
| `$ffd5` | LOAD   | A = 0 load (1 verify); secondary address 0: load to X/Y; 1: to the file's own address. Returns the end address in X/Y; carry set and A = error on failure |
| `$ffd8` | SAVE   | A = zero-page address of a pointer to the start; X/Y = end + 1                                                                                            |
| `$ffc0` | OPEN   | open the file set up by SETLFS/SETNAM                                                                                                                     |
| `$ffc3` | CLOSE  | A = logical file                                                                                                                                          |
| `$ffc6` | CHKIN  | X = logical file becomes the input for CHRIN/GETIN                                                                                                        |
| `$ffc9` | CHKOUT | X = logical file becomes the output for CHROUT                                                                                                            |
| `$ffcc` | CLRCHN | back to keyboard and screen                                                                                                                               |
| `$ffb7` | READST | A = status of the last I/O                                                                                                                                |

## Interrupts

- The CPU's IRQ vector (`$fffe`) leads to the KERNAL, which saves A, X, Y and jumps through `$0314/$0315` (default `$ea31`: keyboard scan, jiffy clock, cursor blink). `$ea81` restores A, X, Y and returns from the interrupt. A handler on `$0314` ends with `jmp $ea31` or `jmp $ea81`.
- BRK goes through `$0316`; NMI (RESTORE, CIA 2) through `$0318`.
- With the KERNAL banked out none of this runs: the App's own handler at `$fffe` must save and restore the registers itself and end in `rti`.
- The routines above need the KERNAL visible and its zero page (`$90-$fa`) and `$0200-$03ff` intact.
