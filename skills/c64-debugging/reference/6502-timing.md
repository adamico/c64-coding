# 6502 (6510) cycle timing

Cycles per instruction by addressing mode. `+1` = one more cycle when the indexed address crosses a page boundary (its high byte differs from the base's).

## Loads, arithmetic, compares

LDA, LDX, LDY, ADC, SBC, AND, ORA, EOR, CMP, CPX, CPY, BIT (where the mode exists):

| Mode             | Example       | Cycles |
| ---------------- | ------------- | ------ |
| immediate        | `lda #$01`    | 2      |
| zero page        | `lda $fb`     | 3      |
| zero page,X / ,Y | `lda $fb,x`   | 4      |
| absolute         | `lda $0400`   | 4      |
| absolute,X / ,Y  | `lda $0400,x` | 4 +1   |
| (zero page,X)    | `lda ($fb,x)` | 6      |
| (zero page),Y    | `lda ($fb),y` | 5 +1   |

## Stores

STA, STX, STY: zero page 3, zero page,X/Y 4, absolute 4. STA only: absolute,X/Y 5, (zero page,X) 6, (zero page),Y 6. Indexed stores always take the extra cycle, whether a page is crossed or not.

## Read-modify-write

ASL, LSR, ROL, ROR, INC, DEC: accumulator 2 (ASL/LSR/ROL/ROR only), zero page 5, zero page,X 6, absolute 6, absolute,X 7.

## Everything else

| Instruction                                                                              | Cycles                  |
| ---------------------------------------------------------------------------------------- | ----------------------- |
| INX, INY, DEX, DEY, TAX, TXA, TAY, TYA, TSX, TXS, CLC, SEC, CLI, SEI, CLD, SED, CLV, NOP | 2                       |
| branch not taken                                                                         | 2                       |
| branch taken                                                                             | 3, or 4 to another page |
| JMP absolute                                                                             | 3                       |
| JMP (indirect)                                                                           | 5                       |
| JSR                                                                                      | 6                       |
| RTS                                                                                      | 6                       |
| RTI                                                                                      | 6                       |
| PHA, PHP                                                                                 | 3                       |
| PLA, PLP                                                                                 | 4                       |
| BRK, and an interrupt's entry                                                            | 7                       |

## Machine budgets

|                        | PAL    | NTSC   |
| ---------------------- | ------ | ------ |
| Cycles per raster line | 63     | 65     |
| Cycles per frame       | 19 656 | 17 095 |

Badlines (one raster line in 8 of the text area) leave only about 20 cycles of a line to the CPU, and each sprite on a line takes about 2 more: see [vic-ii.md](../../c64-layout/reference/vic-ii.md). Code in a raster interrupt that must finish before a given line has to fit in the lines between, with those losses.

An interrupt starts only after the current instruction ends, so its first instruction runs 7 cycles plus 0-7 cycles of jitter after the raster line begins; the KERNAL's IRQ path adds about 29 cycles before the `$0314` handler runs.

## Measuring

At two stops in a Scenario, `s.mon.cmd("r")` shows the STOPWATCH column, the cycles since reset: the difference is what ran in between (`c64-debugging` skill).

## Gotchas

- `jmp ($xxff)` reads the high byte from `$xx00`, not the next page: never put an indirect vector at the end of a page.
- Decimal mode (`sed`) also applies inside interrupts, and the 6502 does not clear it on an interrupt: keep interrupts off around decimal code or `cld` in the handler.
- Zero page addressing is a byte shorter and a cycle faster than absolute; 64tass picks it automatically for addresses below `$100`.
