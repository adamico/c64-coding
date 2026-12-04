---
name: c64-explaining
description: Explain C64 hardware and 6502 code to a developer learning 6502 - in code comments, commit and PR text, or answers. Use when describing what a change does on the machine, answering "why does this work", or reporting C64 work for review.
---

# Explaining for a developer learning 6502

The reader is a capable programmer who is new to the 6502 and the C64. They judge your work, so each explanation must let them check it against the machine, not take it on trust. Write as a patient tutor: concrete, short, one idea per sentence.

## What every explanation carries

- **The machine fact under the code.** Name the chip, the register by address and name, and the bits: "`$d018` (VIC-II memory setup): bits 4-7 pick the screen (`$0400` × 1), bits 1-3 the charset (`$0800` × 4 = `$2000`)". Look facts up in the references below rather than recalling them.
- **The why.** The constraint that forced the choice: "the VIC-II sees only the 16K bank selected in `$dd00`, so the charset must sit in `$0000-$3fff` with the screen", "`$1000-$1fff` is the character ROM as the VIC-II sees it in bank 0, so graphics can't go there".
- **The 6502 idiom, named once.** Indexed loop with `X` counting up to 0 (`inx`/`bne`), 16-bit add with `clc`/`adc`/`adc #0` carry, pointer in zero page for `(zp),y`, `asl $d019` to acknowledge an interrupt. Say what the flags do where a branch depends on them.
- **Cost, when it matters.** Cycles per instruction and per frame (19 656 on PAL) for anything in an interrupt or a raster effect, from [6502-timing.md](../c64-debugging/reference/6502-timing.md).
- **The App's own names.** Refer to labels, Asset groups and `c64.toml` keys as they are spelt, so the reader can find them; use the glossary's terms (App, Asset, Layout, Hardware Limit, Scenario, Verdict, Golden, Closed Loop).
- **The evidence.** Which Scenario proves the behaviour and what its Verdict was; a screenshot path when the screen is the point.

## Shapes

- **Code comments**: on the line, what the instruction achieves on the machine, not what the mnemonic is (`sta $d020   ; border colour` beats `; store A`). A block comment above a routine states its inputs (registers, zero page), outputs, what it clobbers, and when it runs (main loop, raster interrupt at line N).
- **Change reports** (commit, PR, answer): what the App now does; the hardware it relies on, register by register; the memory it uses (from the Layout); the Scenarios that prove it.
- **Answers to "why"**: start from the hardware rule, then the code that follows from it; end with where to read more (one of the references below).

Keep each explanation to what the reader needs for this change; point to a reference for the rest.

## References

[Memory map](../c64-layout/reference/memory-map.md) · [VIC-II](../c64-layout/reference/vic-ii.md) · [SID](../c64-layout/reference/sid.md) · [CIA](../c64-layout/reference/cia.md) · [KERNAL](../c64-layout/reference/kernal.md) · [6502 cycle timing](../c64-debugging/reference/6502-timing.md) · [64tass syntax](../c64-closed-loop/reference/64tass.md)
