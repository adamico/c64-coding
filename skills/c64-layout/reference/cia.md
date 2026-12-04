# CIA 1 and CIA 2 (6526)

Two identical chips: CIA 1 at `$dc00` drives the keyboard, joysticks and the IRQ line; CIA 2 at `$dd00` the VIC bank, the serial bus and the NMI line.

## Registers (offsets from `$dc00` / `$dd00`)

| Offset | Register                                                                                                                                                        |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| +0     | port A data (PRA)                                                                                                                                               |
| +1     | port B data (PRB)                                                                                                                                               |
| +2     | port A direction: 1 = output                                                                                                                                    |
| +3     | port B direction                                                                                                                                                |
| +4/+5  | timer A: read the current count, write the latch (low, high)                                                                                                    |
| +6/+7  | timer B, the same                                                                                                                                               |
| +8-+b  | time of day: tenths, seconds, minutes, hours (BCD)                                                                                                              |
| +c     | serial shift register                                                                                                                                           |
| +d     | interrupt control (ICR), below                                                                                                                                  |
| +e     | timer A control (CRA): bit 0 start, 3 one-shot, 4 force load the latch, 5 count CNT pulses instead of cycles, 7 TOD at 50 Hz                                    |
| +f     | timer B control (CRB): bits 0, 3, 4 as CRA; bits 5-6 count `%00` cycles, `%01` CNT pulses, `%10` timer A underflows, `%11` timer A underflows while CNT is high |

Timers count down at the CPU clock and interrupt (if enabled) when they pass 0, then reload from the latch.

**ICR** (+d): reading returns the flags (bit 0 timer A, 1 timer B, 2 TOD alarm, 3 shift register, 4 FLAG pin, 7 any enabled one fired) and clears them, which acknowledges the interrupt. Writing sets the mask: bit 7 = 1 sets the bits written as 1, bit 7 = 0 clears them. `lda #$7f : sta $dc0d` turns all CIA 1 interrupts off.

## CIA 1 (`$dc00`): keyboard, joysticks, IRQ

- **Joysticks**, active low (a pressed direction reads 0): bit 0 up, 1 down, 2 left, 3 right, 4 fire. Port 2 reads at `$dc00`, port 1 at `$dc01`. Most games use port 2, since port 1 shares lines with the keyboard.

  ```
  lda $dc00
  and #%00010000      ; fire on port 2?
  beq fire_pressed
  ```

- **Keyboard**: write a column mask to `$dc00` (0 bits select columns, `$dc02` = `$ff`), read the rows from `$dc01` (0 = pressed). The KERNAL scans it from its IRQ; with that running, use GETIN rather than scanning yourself.
- **IRQ**: the KERNAL runs timer A as its 60 Hz interrupt (keyboard scan, jiffy clock), on PAL too. Turn it off with `$7f` to `$dc0d` before taking the IRQ for raster interrupts, and read `$dc0d` in a handler that uses CIA interrupts.

## CIA 2 (`$dd00`): VIC bank, serial bus, NMI

- `$dd00` bits 0-1 select the VIC bank, inverted (`%11` = bank 0 at `$0000`, `%00` = bank 3 at `$c000`); see [vic-ii.md](vic-ii.md). Bits 3-7 are the serial bus (disk drive) and RS-232: change only bits 0-1.
- CIA 2's interrupts go to NMI (vector `$0318`, or `$fffa` with the KERNAL banked out), as does the RESTORE key.
