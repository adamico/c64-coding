# VIC-II (6569 PAL, 6567 NTSC)

## Registers (`$d000-$d02e`)

| Address       | Register                                                                                                                                                                                                                                          |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `$d000-$d00f` | sprite 0-7 X (low 8 bits) and Y, in pairs: `$d000` X0, `$d001` Y0, ...                                                                                                                                                                            |
| `$d010`       | bit n: bit 8 of sprite n's X                                                                                                                                                                                                                      |
| `$d011`       | bit 7: bit 8 of the raster line (read) / of the raster compare (write); bit 6 ECM; bit 5 BMM (bitmap); bit 4 DEN (display on); bit 3 RSEL (1 = 25 rows); bits 0-2 vertical scroll. Default `$1b`                                                  |
| `$d012`       | raster line, bits 0-7 (read); raster interrupt line, bits 0-7 (write)                                                                                                                                                                             |
| `$d013/$d014` | light pen X/Y                                                                                                                                                                                                                                     |
| `$d015`       | sprite enable, bit per sprite                                                                                                                                                                                                                     |
| `$d016`       | bit 4 MCM (multicolour); bit 3 CSEL (1 = 40 columns); bits 0-2 horizontal scroll. Default `$c8`                                                                                                                                                   |
| `$d017`       | sprite double height                                                                                                                                                                                                                              |
| `$d018`       | memory setup: bits 4-7 screen at `n × $0400`; bits 1-3 charset at `n × $0800`; in bitmap mode bit 3 bitmap at `$0000` or `$2000`. All within the VIC bank. Default `$15` (screen `$0400`, charset `$1000` = ROM upper case), `$17` for lower case |
| `$d019`       | interrupt flags: bit 0 raster, 1 sprite-background collision, 2 sprite-sprite collision, 3 light pen, 7 any. Write 1s to acknowledge                                                                                                              |
| `$d01a`       | interrupt enable, same bits 0-3                                                                                                                                                                                                                   |
| `$d01b`       | sprite priority: 1 = behind the background's foreground pixels                                                                                                                                                                                    |
| `$d01c`       | sprite multicolour                                                                                                                                                                                                                                |
| `$d01d`       | sprite double width                                                                                                                                                                                                                               |
| `$d01e`       | sprite-sprite collisions (reading clears)                                                                                                                                                                                                         |
| `$d01f`       | sprite-background collisions (reading clears)                                                                                                                                                                                                     |
| `$d020`       | border colour                                                                                                                                                                                                                                     |
| `$d021`       | background colour 0                                                                                                                                                                                                                               |
| `$d022-$d024` | background colours 1-3 (multicolour text, ECM)                                                                                                                                                                                                    |
| `$d025/$d026` | sprite multicolours 0 and 1                                                                                                                                                                                                                       |
| `$d027-$d02e` | sprite 0-7 colours                                                                                                                                                                                                                                |

Colours are 0-15: black, white, red, cyan, purple, green, blue, yellow, orange, brown, light red, dark grey, grey, light green, light blue, light grey. Only the low nybble of colour registers counts (they read back with the high nybble set).

## What the VIC-II sees

- **Bank**: one 16K bank, selected by CIA 2 `$dd00` bits 0-1, inverted: `%11` bank 0 `$0000-$3fff` (default), `%10` bank 1 `$4000`, `%01` bank 2 `$8000`, `%00` bank 3 `$c000`. Change only those bits:

  ```
  lda $dd00
  and #%11111100
  ora #%10            ; bank 1
  sta $dd00
  ```

- **Character ROM shadow**: in banks 0 and 2 the VIC-II sees the character ROM at `$1000-$1fff` / `$9000-$9fff` instead of RAM. Charsets `$1000` (upper case) and `$1800` (lower case) there are the ROM fonts.
- **RAM only otherwise**: it ignores `$01` and reads RAM under BASIC and KERNAL ROM and under I/O.
- **Colour RAM** is always `$d800`, whatever the bank.
- **Sprite pointers**: the last 8 bytes of the current screen (`screen + $3f8`). Pointer n shows the 64 bytes at `bank + n × 64`.

## Display modes

| Mode                | `$d011` ECM/BMM, `$d016` MCM | Pixels                                                                                                                                                     |
| ------------------- | ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Standard text       | 0/0, 0                       | 8x8 cells: bit 1 = colour RAM, bit 0 = `$d021`                                                                                                             |
| Multicolour text    | 0/0, 1                       | cells with colour RAM bit 3 set are 4x8 double-wide: `00` `$d021`, `01` `$d022`, `10` `$d023`, `11` colour RAM bits 0-2 (colours 0-7); others are standard |
| Extended background | 1/0, 0                       | screen code bits 6-7 pick `$d021-$d024` as background; 64 characters                                                                                       |
| Hires bitmap        | 0/1, 0                       | 320x200, per 8x8 cell: bit 1 = screen RAM high nybble, bit 0 = low nybble                                                                                  |
| Multicolour bitmap  | 0/1, 1                       | 160x200: `00` `$d021`, `01` screen high nybble, `10` screen low nybble, `11` colour RAM                                                                    |

Sprites: 24x21 pixels, 63 bytes (3 bytes a row), in a 64-byte block. Multicolour sprites are 12x21 double-wide: `01` `$d025`, `10` the sprite's own colour, `11` `$d026`, `00` transparent.

## Timing

|                   | PAL (6569)  | NTSC (6567R8) |
| ----------------- | ----------- | ------------- |
| CPU clock         | 985 248 Hz  | 1 022 727 Hz  |
| Cycles per line   | 63          | 65            |
| Lines per frame   | 312 (0-311) | 263 (0-262)   |
| Cycles per frame  | 19 656      | 17 095        |
| Frames per second | 50.12       | 59.83         |

- The 25-row display window covers raster lines 51-250 (`$33-$fa`) with the default vertical scroll.
- **Badlines**: on a line in `$30-$f7` whose low 3 bits equal the vertical scroll (with the display on), the VIC-II fetches the next character row and stops the CPU for 40-43 cycles (about 20 of 63 are left on PAL). One line in 8 of the text area.
- Each sprite on a line takes about 2 cycles from the CPU, plus a few cycles of overhead for the first.
- The raster line counts past 255: read bit 7 of `$d011` with `$d012`.

## A raster interrupt with the KERNAL running

```
        sei
        lda #$7f
        sta $dc0d       ; CIA 1: no timer interrupts
        lda $dc0d       ; acknowledge any pending one
        lda #<irq
        sta $0314
        lda #>irq
        sta $0315
        lda #250
        sta $d012       ; interrupt on line 250
        lda $d011
        and #$7f        ; bit 8 of the line: 0
        sta $d011
        lda #1
        sta $d01a       ; enable the raster interrupt
        cli
        ...
irq     asl $d019       ; acknowledge (writes back bit 0 set)
        ; work for this frame, e.g. jsr theme_play
        jmp $ea31       ; KERNAL: keyboard scan, jiffy clock, then return
```

The KERNAL has saved A, X and Y before jumping through `$0314`; `$ea31` restores them. Use `jmp $ea81` instead to skip the keyboard scan (then GETIN sees no new keys). An unacknowledged `$d019` re-triggers the interrupt at once, forever.
