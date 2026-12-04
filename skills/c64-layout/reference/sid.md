# SID (6581, 8580)

Registers `$d400-$d41c`. `$d400-$d418` are write-only (reading them gives nothing useful): keep a copy in RAM of anything you need to change bit by bit.

## Voices

Voice 1 at `$d400`, voice 2 at `$d407`, voice 3 at `$d40e`; offsets:

| Offset | Register                                                                              |
| ------ | ------------------------------------------------------------------------------------- |
| +0/+1  | frequency, low/high byte                                                              |
| +2/+3  | pulse width, 12 bits: low byte, then bits 8-11 in the low nybble (`$800` = square)    |
| +4     | control: bit 0 GATE, 1 SYNC, 2 RING, 3 TEST, 4 triangle, 5 sawtooth, 6 pulse, 7 noise |
| +5     | attack (bits 4-7), decay (bits 0-3)                                                   |
| +6     | sustain level (bits 4-7), release (bits 0-3)                                          |

Setting GATE starts attack, then decay to the sustain level, held while GATE stays 1; clearing it starts release. Set ADSR before setting GATE. Sync and ring modulation use the previous voice (voice 3 for voice 1).

Frequency value = Hz × 16 777 216 / clock: Hz × 17.03 on PAL (985 248 Hz), Hz × 16.40 on NTSC (1 022 727 Hz). A4 (440 Hz) is `$1d45` on PAL.

| Value | Attack | Decay / release |
| ----- | ------ | --------------- |
| 0     | 2 ms   | 6 ms            |
| 1     | 8 ms   | 24 ms           |
| 2     | 16 ms  | 48 ms           |
| 3     | 24 ms  | 72 ms           |
| 4     | 38 ms  | 114 ms          |
| 5     | 56 ms  | 168 ms          |
| 6     | 68 ms  | 204 ms          |
| 7     | 80 ms  | 240 ms          |
| 8     | 100 ms | 300 ms          |
| 9     | 250 ms | 750 ms          |
| 10    | 500 ms | 1.5 s           |
| 11    | 800 ms | 2.4 s           |
| 12    | 1 s    | 3 s             |
| 13    | 3 s    | 9 s             |
| 14    | 5 s    | 15 s            |
| 15    | 8 s    | 24 s            |

## Filter and volume

| Address | Register                                                                                              |
| ------- | ----------------------------------------------------------------------------------------------------- |
| `$d415` | filter cutoff, bits 0-2                                                                               |
| `$d416` | filter cutoff, bits 3-10                                                                              |
| `$d417` | resonance (bits 4-7); route through the filter: bit 0 voice 1, 1 voice 2, 2 voice 3, 3 external input |
| `$d418` | bits 0-3 volume; bit 4 low-pass, 5 band-pass, 6 high-pass; bit 7 voice 3 off (silent, still readable) |

## Read-only

| Address       | Register                       |
| ------------- | ------------------------------ |
| `$d419/$d41a` | paddle X/Y                     |
| `$d41b`       | voice 3 oscillator, top 8 bits |
| `$d41c`       | voice 3 envelope               |

Random numbers: voice 3 frequency `$ffff`, control `$80` (noise), then read `$d41b`.

## Music and effects in an App

<!-- PLACEHOLDER (issue #14): sound effects. Describe the Toolkit's sound-effect routine and which voice it borrows once #14 is merged. -->

Music comes from `.sid` files placed by the Layout (`c64-layout` skill): call `<tune>_init` with the song in A once, and `<tune>_play` once a frame from the raster interrupt. The Toolkit's sound effects are not documented yet; an effect written by hand must not write a voice the tune is using in the same frame.
