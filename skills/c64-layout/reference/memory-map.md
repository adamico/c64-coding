# C64 memory map

Addresses are hex. "Free" means unused by BASIC and the KERNAL while both are in use.

## The processor port: `$00`/`$01`

`$00` is the data direction register (default `$2f`); `$01` selects what the CPU sees in `$a000-$bfff`, `$d000-$dfff` and `$e000-$ffff`. Bit 0 LORAM, bit 1 HIRAM, bit 2 CHAREN; bits 3-5 drive the cassette.

| `$01`           | `$a000-$bfff` | `$d000-$dfff` | `$e000-$ffff` |
| --------------- | ------------- | ------------- | ------------- |
| `$37` (default) | BASIC ROM     | I/O           | KERNAL ROM    |
| `$36`           | RAM           | I/O           | KERNAL ROM    |
| `$35`           | RAM           | I/O           | RAM           |
| `$34`           | RAM           | RAM           | RAM           |
| `$33`           | BASIC ROM     | character ROM | KERNAL ROM    |
| `$32`           | RAM           | character ROM | KERNAL ROM    |
| `$31`           | RAM           | character ROM | RAM           |
| `$30`           | RAM           | RAM           | RAM           |

(Without a cartridge.) Writes to a ROM area always go to the RAM underneath; reads see the ROM. The VIC-II never sees the ROMs except the character ROM shadow (see [vic-ii.md](vic-ii.md)), and it always reads RAM, whatever `$01` says. With the KERNAL banked out (`$35`, `$34`), interrupts go through the hardware vectors at `$fffa-$ffff` in RAM, so set them first, with interrupts off.

## RAM

| Range         | Use                                                                                                                                                  |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `$0002`       | free                                                                                                                                                 |
| `$0003-$008f` | BASIC work area; usable if the App never returns to BASIC                                                                                            |
| `$0090-$00fa` | KERNAL work area (`$a0-$a2` jiffy clock, `$c5` last key, `$c6` keys in buffer, `$d1/$d2` cursor line pointer, `$d3` cursor column, `$d6` cursor row) |
| `$00fb-$00fe` | free                                                                                                                                                 |
| `$00ff`       | BASIC                                                                                                                                                |
| `$0100-$01ff` | stack (the 6502's, fixed)                                                                                                                            |
| `$0200-$0258` | BASIC input buffer                                                                                                                                   |
| `$0277-$0280` | keyboard buffer (10 keys); `$c6` holds the count                                                                                                     |
| `$0286`       | text colour for CHROUT                                                                                                                               |
| `$0288`       | high byte of the screen the KERNAL prints to (`$04`)                                                                                                 |
| `$0291`       | `$80` locks the Shift+C= character-set switch                                                                                                        |
| `$02a6`       | 1 on a PAL machine, 0 on NTSC (set by the KERNAL at reset)                                                                                           |
| `$02a7-$02ff` | free                                                                                                                                                 |
| `$0314/$0315` | IRQ vector (KERNAL default `$ea31`)                                                                                                                  |
| `$0316/$0317` | BRK vector                                                                                                                                           |
| `$0318/$0319` | NMI vector (RESTORE key, CIA 2)                                                                                                                      |
| `$033c-$03fb` | cassette buffer; free without tape                                                                                                                   |
| `$0400-$07e7` | default screen (40x25 screen codes)                                                                                                                  |
| `$07f8-$07ff` | sprite pointers for the default screen                                                                                                               |
| `$0800`       | must be 0 for BASIC; programs load at `$0801`                                                                                                        |
| `$0801-$9fff` | BASIC program space (38 911 bytes)                                                                                                                   |
| `$a000-$bfff` | RAM under BASIC ROM                                                                                                                                  |
| `$c000-$cfff` | free RAM, never under a ROM                                                                                                                          |
| `$e000-$ffff` | RAM under KERNAL ROM                                                                                                                                 |

## I/O (`$d000-$dfff` with `$01` = `$35`-`$37`)

| Range         | Chip                                                                                                            |
| ------------- | --------------------------------------------------------------------------------------------------------------- |
| `$d000-$d02e` | VIC-II, repeated every 64 bytes to `$d3ff` ([vic-ii.md](vic-ii.md))                                             |
| `$d400-$d41c` | SID, repeated every 32 bytes to `$d7ff` ([sid.md](sid.md))                                                      |
| `$d800-$dbe7` | colour RAM: 1000 nybbles, one per screen cell, fixed here whatever the VIC bank; the high nybble reads as noise |
| `$dc00-$dc0f` | CIA 1: keyboard, joysticks, IRQ timer ([cia.md](cia.md))                                                        |
| `$dd00-$dd0f` | CIA 2: VIC bank, serial bus, NMI timer ([cia.md](cia.md))                                                       |
| `$de00-$dfff` | I/O 1 and 2: cartridges and expansions (REU registers at `$df00`)                                               |

## ROM

| Range         | Contents                                                                                       |
| ------------- | ---------------------------------------------------------------------------------------------- |
| `$a000-$bfff` | BASIC                                                                                          |
| `$d000-$dfff` | character ROM, when CHAREN is 0: `$d000` upper case and graphics, `$d800` lower and upper case |
| `$e000-$ffff` | KERNAL; jump table `$ff81-$fff3` ([kernal.md](kernal.md))                                      |
| `$fffa/$fffb` | NMI vector                                                                                     |
| `$fffc/$fffd` | RESET vector                                                                                   |
| `$fffe/$ffff` | IRQ and BRK vector                                                                             |
