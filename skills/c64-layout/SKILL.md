---
name: c64-layout
description: Plan a C64 App's memory - VIC bank, screen, charset, sprites, bitmap, music, code, zero page and interrupts - and express it as the Layout in c64.toml. Use before adding graphics, music or interrupts, when memory gets tight, or when the build reports a `Layout:` error.
---

# Planning the Layout

Plan memory before writing the code that depends on it: moving a charset or the VIC bank later means rewriting every address and `$d018`/`$dd00` value. The plan is done when every item below has an address range, none overlap, and the graphics rules hold.

1. **VIC bank.** Pick the 16K bank the VIC-II will see (`[layout] vic_bank`, 0-3 = `$0000`, `$4000`, `$8000`, `$c000`). Every screen, charset, sprite and bitmap must be inside it. Banks 0 and 2 see the character ROM at `$1000-$1fff` (`$9000-$9fff`): no graphics there, but the ROM font is free to use. Bank 0 is simplest while the App fits; bank 3 puts graphics under the KERNAL and next to I/O, leaving `$0801-$bfff` for code.
2. **Screen** (1000 bytes on a 1K boundary, sprite pointers in its last 8 bytes, `+$3f8`) and **charset** (2K boundary) or **bitmap** (8K boundary, `+$0000` or `+$2000` in the bank, plus a 1K-aligned screen).
3. **Sprites**: 64 bytes each, 64-byte aligned, at most 256 per bank, and not on the screen or charset.
4. **Music**: each tune is relocated by whole pages and keeps its low address byte (`$xx00` for most trackers); reserve its size plus the player's zero page.
5. **Code and data**: the App's source places itself (`* = $0801` with a BASIC stub). Leave a gap between the end of code and the first Asset region for growth; the build stops on overlap.
6. **Zero page**: list the bytes the App uses; `$fb-$fe` and `$02` are free while BASIC and the KERNAL are in use, more if they are switched off ([memory map](reference/memory-map.md)).
7. **Interrupts**: decide what runs in the raster interrupt (music play, sprite updates) and on which lines; keep the KERNAL's IRQ (`jmp $ea31` at the end) or bank it out and own `$fffe` ([VIC-II](reference/vic-ii.md), [CIA](reference/cia.md), [KERNAL](reference/kernal.md)).

Write the plan as comments above `[layout]` in `c64.toml`, as a table of ranges, so the next change starts from it.

## Expressing it in `c64.toml`

`[layout]` holds `vic_bank` and one address per Asset group; each `[assets.<group>]` names its `kind` and settings. Addresses are `"$2000"` or `0x2000`. Colours are numbers 0-15 or names (`"black"`, `"white"`, `"red"`, `"cyan"`, `"purple"`, `"green"`, `"blue"`, `"yellow"`, `"orange"`, `"brown"`, `"light red"`, `"dark grey"`, `"grey"`, `"light green"`, `"light blue"`, `"light grey"`).

```toml
# Bank 0: screen $0400, code $0801-$1fff, charset $2000, sprites $2800, music $3000
[layout]
vic_bank = 0
level = "$2000"
sprites = "$2800"
music = "$3000"

[assets.level]
kind = "charset"
mode = "multicolour"                  # or "hires"
background = "blue"                   # $d021
colours = ["dark grey", "white"]      # multicolour: $d022, $d023
file = "assets/level.png"             # or a CharPad .ctm (then no mode/background/colours)

[assets.sprites]
kind = "sprites"
mode = "hires"                        # or "multicolour" with colours = [$d025, $d026]
files = ["assets/ball.png", { path = "assets/ghost.png", frames = 4 }]   # or SpritePad .spd

[assets.music]
kind = "music"
files = ["assets/theme.sid"]          # PSID files from any tracker
```

A bitmap group: `kind = "bitmap"`, `mode`, `file` (320x200, or 160x200 multicolour), `screen = "$xxxx"` (required), and in multicolour optional `colours = "$xxxx"` (default: right after the bitmap) and `background`.

Each group's labels and constants are generated into `build/assets/assets.asm`, assembled after the App's source, so code uses them with no `.include`; read that file for the exact names. In short:

| Kind                      | Labels                                                              | Constants                                                                                                                      |
| ------------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| charset `level`           | `level`, `level_charset`, `level_map`, `level_colours`, `level_end` | `level_width`, `level_height`, `level_characters`, `level_d018`, `level_mode_bits`, `level_background`, `level_multicolour1/2` |
| sprites, per file `ghost` | `ghost`, `ghost_frame0`...                                          | `ghost_frames`, `ghost_pointer`, `ghost_colour`; group: `<group>_multicolour1/2`                                               |
| bitmap `title`            | `title`, `title_bitmap`, `title_screen`, `title_colours`            | `title_background`, `title_multicolour`, `title_d018`                                                                          |
| music, per file `theme`   | `theme`, `theme_init` (A = song), `theme_play` (once a frame)       | `theme_songs`, `theme_start_song`                                                                                              |

`<x>_d018` holds only the charset or bitmap bits relative to the VIC bank, except a bitmap's, which includes its screen; OR the screen bits into a charset's yourself (`lda #$10 | level_d018` for a screen at `$0400` in bank 0). Code still sets `$dd00` for banks other than 0.

<!-- PLACEHOLDER (issue #14): sound effects. Replace with the sound-effect kind's schema, labels and the voice it borrows from the music player once #14 is merged. -->

**Sound effects: not documented yet.** The sound-effect Asset kind is still being built. A `kind` the installed Toolkit lacks fails the build with the list of kinds it has; until this section describes sound effects, write them in code against the [SID reference](reference/sid.md).

## What the build checks

Before assembling, and again against the code's memory map after, the build stops with a `Layout:` error naming the regions, addresses and rule when:

- two regions overlap, or a region overlaps the code;
- a graphics region is outside the active VIC bank, or on the character ROM shadow in bank 0 or 2;
- a region runs past `$ffff`, or a group misses its alignment (charset 2K, bitmap 8K, sprites 64 bytes);
- a group has no address in `[layout]`, or `[layout]` names a group with no `[assets.<group>]`.

Fix the plan (move the region, change `vic_bank`), then the code that depends on it. The build does not check zero page, screen RAM position, or what interrupts touch: those stay in your plan.
