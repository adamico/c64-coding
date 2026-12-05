---
name: c64-layout
description: Plan a C64 App's memory - VIC bank, screen, charset, sprites, bitmap, music, sound effects, code, zero page and interrupts - and express it as the Layout in c64.toml. Use before adding graphics, music, sound effects or interrupts, when memory gets tight, or when the build reports a `Layout:` error.
---

# Planning the Layout

Plan memory before writing the code that depends on it: moving a charset or the VIC bank later means rewriting every address and `$d018`/`$dd00` value. The plan is done when every item below has an address range, none overlap, and the graphics rules hold.

1. **VIC bank.** Pick the 16K bank the VIC-II will see (`[layout] vic_bank`, 0-3 = `$0000`, `$4000`, `$8000`, `$c000`). Every screen, charset, sprite and bitmap must be inside it. Banks 0 and 2 see the character ROM at `$1000-$1fff` (`$9000-$9fff`): no graphics there, but the ROM font is free to use. Bank 0 is simplest while the App fits; bank 3 puts graphics under the KERNAL and next to I/O, leaving `$0801-$bfff` for code.
2. **Screen** (1000 bytes on a 1K boundary, sprite pointers in its last 8 bytes, `+$3f8`) and **charset** (2K boundary) or **bitmap** (8K boundary, `+$0000` or `+$2000` in the bank, plus a 1K-aligned screen).
3. **Sprites**: 64 bytes each, 64-byte aligned, at most 256 per bank, and not on the screen or charset.
4. **Music and sound effects**: each tune is relocated by whole pages and keeps its low address byte (`$xx00` for most trackers); reserve its size plus the player's zero page. The sound-effect group holds the Toolkit's routine and the effect tables; when it borrows a voice from the music it must start a page. See [Music and sound effects](#music-and-sound-effects).
5. **Code and data**: the App's source places itself (`* = $0801` with a BASIC stub). Leave a gap between the end of code and the first Asset region for growth; the build stops on overlap.
6. **Zero page**: list the bytes the App uses; `$fb-$fe` and `$02` are free while BASIC and the KERNAL are in use, more if they are switched off ([memory map](reference/memory-map.md)).
7. **Interrupts**: decide what runs in the raster interrupt (music play, sprite updates) and on which lines; keep the KERNAL's IRQ (`jmp $ea31` at the end) or bank it out and own `$fffe` ([VIC-II](reference/vic-ii.md), [CIA](reference/cia.md), [KERNAL](reference/kernal.md)).

Write the plan as comments above `[layout]` in `c64.toml`, as a table of ranges, so the next change starts from it.

## Expressing it in `c64.toml`

`[layout]` holds `vic_bank` and one address per Asset group; each `[assets.<group>]` names its `kind` and settings. Addresses are `"$2000"` or `0x2000`. Colours are numbers 0-15 or names (`"black"`, `"white"`, `"red"`, `"cyan"`, `"purple"`, `"green"`, `"blue"`, `"yellow"`, `"orange"`, `"brown"`, `"light red"`, `"dark grey"`, `"grey"`, `"light green"`, `"light blue"`, `"light grey"`).

```toml
# Bank 0: screen $0400, code $0801-$1fff, charset $2000, sprites $2800,
# music $3000, sound effects $3800
[layout]
vic_bank = 0
level = "$2000"
sprites = "$2800"
music = "$3000"
sfx = "$3800"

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

[assets.sfx]
kind = "sfx"
files = ["assets/effects.sfx"]        # text tables, below
voice = 3                             # the SID voice an effect uses: 1, 2 or 3 (default 3)
music = "music"                       # optional: borrow that voice from this music group
```

A bitmap group: `kind = "bitmap"`, `mode`, `file` (320x200, or 160x200 multicolour), `screen = "$xxxx"` (required), and in multicolour optional `colours = "$xxxx"` (default: right after the bitmap) and `background`.

Each group's labels and constants are generated into `build/assets/assets.asm`, assembled after the App's source, so code uses them with no `.include`; read that file for the exact names. In short:

| Kind                      | Labels                                                              | Constants                                                                                                                      |
| ------------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| charset `level`           | `level`, `level_charset`, `level_map`, `level_colours`, `level_end` | `level_width`, `level_height`, `level_characters`, `level_d018`, `level_mode_bits`, `level_background`, `level_multicolour1/2` |
| sprites, per file `ghost` | `ghost`, `ghost_frame0`...                                          | `ghost_frames`, `ghost_pointer`, `ghost_colour`; group: `<group>_multicolour1/2`                                               |
| bitmap `title`            | `title`, `title_bitmap`, `title_screen`, `title_colours`            | `title_background`, `title_multicolour`, `title_d018`                                                                          |
| music, per file `theme`   | `theme`, `theme_init` (A = song), `theme_play` (once a frame)       | `theme_songs`, `theme_start_song`                                                                                              |
| sfx `sfx`                 | `sfx_start`, `sfx_update`, `sfx_playing`, `sfx_<effect>_data`       | `sfx_<effect>` (its number), `sfx_effects`                                                                                     |

`<x>_d018` holds only the charset or bitmap bits relative to the VIC bank, except a bitmap's, which includes its screen; OR the screen bits into a charset's yourself (`lda #$10 | level_d018` for a screen at `$0400` in bank 0). Code still sets `$dd00` for banks other than 0.

## Music and sound effects

**Music** tunes are moved by whole 256-byte pages, so each keeps the low address byte it was composed for: a tune made at `$1000` goes to a `$xx00` address. Several files in one group sit back to back. RSID files, tunes that write outside their own memory, and players using undocumented opcodes are refused. The include's comments list the zero page each player uses: keep the App off it. Call `<tune>_init` once with the song in A (`lda #theme_start_song`), then `<tune>_play` once a frame from the raster interrupt.

**Making a tune**: GoatTracker 2 and its fork GTUltra export what the build needs. `c64 authoring gtultra` installs the GTUltra build the Toolkit pins for this machine and puts `gtultra` on `PATH`; on another platform, use its [releases page](https://github.com/jpage8580/GTUltra/releases). Press F9 to pack and relocate. Choose a `$xx00` start address (the default `$1000` is fine), set two consecutive zero-page bytes the App doesn't use (the default `$fc-$fd` overlaps the free `$fb-$fe`), and save as SID. Leave "zeropage ghostregs" off: with it the player never writes the SID itself, so it is silent and sound effects can't borrow a voice. Leave the player's own "sound effect support" off too, and use the sfx group below.

**Sound effects** are text tables (`#` starts a comment); `steps` may run over several lines:

```
effect jump
    wave     pulse              # triangle, sawtooth, pulse or noise
    pulse    $0800              # pulse width $000-$fff (pulse only; default $0800)
    envelope 0 9 0 0            # attack decay sustain release, 0-15 each
    steps    A4 C#5 $2000*3     # one frequency a frame: a note (C4, F#3, Bb2; A4 = 440 Hz)
                                # or a SID value; *n holds it n frames; at most 255 frames
```

Play one with `lda #sfx_jump` / `jsr sfx_start` (main code or interrupt; X and Y are lost; it cuts off any effect playing). Call `jsr sfx_update` once a frame in the raster interrupt, right after the music's `<tune>_play`.

With `music` set, the build redirects the player's SID writes to a 25-byte copy at the start of the sfx group (so its address must end in `$00`), and `sfx_update` copies it to the SID, all but the borrowed voice while an effect plays. **Without `sfx_update` every frame, the music is silent.** Without `music`, effects write their voice directly and fade out by their release. Register details: [SID reference](reference/sid.md).

## What the build checks

Before assembling, and again against the code's memory map after, the build stops with a `Layout:` error naming the regions, addresses and rule when:

- two regions overlap, or a region overlaps the code;
- a graphics region is outside the active VIC bank, or on the character ROM shadow in bank 0 or 2;
- a region runs past `$ffff`, or a group misses its alignment (charset 2K, bitmap 8K, sprites 64 bytes, a tune's low address byte, an sfx group with `music` on a page);
- a group has no address in `[layout]`, or `[layout]` names a group with no `[assets.<group>]`.

Fix the plan (move the region, change `vic_bank`), then the code that depends on it. The build does not check zero page, screen RAM position, or what interrupts touch: those stay in your plan.
