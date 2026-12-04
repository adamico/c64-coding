# 64tass syntax

What `c64 build` runs, from the App's root: `64tass --quiet --vice-labels -l build/<name>.lbl -o build/<name>.prg <source>`, followed by `--map` and `build/assets/assets.asm` when the App has Assets. The defaults that follow from it: symbols are **case-insensitive** (no `-C`), text uses the **raw** encoding (no `-a`), and the output is a `.prg` with a 2-byte load address. Every example below was assembled with the pinned 64tass.

## Lines and numbers

```
label   lda #$0f        ; comment
        lda #%00001111  ; binary
        lda #15         ; decimal
        lda #'a'        ; a character, in the current encoding
```

A label starts in column 1; an instruction or directive is indented. `*` is the current address: `* = $0801` places what follows.

## Labels and constants

| Form                       | Meaning                                                                                                                    |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `name` (column 1)          | address label; goes into the VICE label file                                                                               |
| `name = $d020`             | constant; **not** in the label file, so Scenarios cannot read it by name                                                   |
| `name := 1`, `name .var 1` | variable, may be redefined (`n := n + 1`)                                                                                  |
| `-` / `+`                  | anonymous labels: `bne -` jumps to the nearest `-` above, `bcc +` to the nearest `+` below; `--` / `++` the second nearest |
| `_name`                    | cheap local: scoped to the last ordinary label above it                                                                    |
| `<expr`, `>expr`           | low and high byte: `lda #<message` / `ldx #>message`                                                                       |

Symbol lookup ignores case (`Speed` finds `SPEED`), but the label file keeps the source spelling, and Scenario labels are exact: write `s.read_byte("MainLoop")` for `MainLoop`. Nested labels appear in the label file joined by `:` (`player:update`, `print:loop:_done`); reach them that way from a Scenario and with `.` in source (`jsr player.update`).

## Scopes

```
print   .proc           ; assembled only if `print` is referenced somewhere
        ldy #0
loop    lda (zp),y
        beq _done       ; local to `loop`
        jsr $ffd2
        iny
        bne loop
_done   rts
        .pend

vars    .block          ; always assembled; vars.x from outside
x       .byte 0
        .bend
```

A `.proc` nobody references is left out of the program entirely: its labels are missing and a Scenario waiting on them times out.

## Data

| Directive                                           | Emits                                       |
| --------------------------------------------------- | ------------------------------------------- |
| `.byte 1, $ff, %0101`                               | bytes                                       |
| `.word start, $1234`                                | 16-bit little-endian                        |
| `.dword $11223344`                                  | 32-bit little-endian                        |
| `.fill 16` / `.fill 16, $20`                        | 16 bytes, unset (zero in a .prg) / of `$20` |
| `.text "HI", 0`                                     | the string in the current encoding, then 0  |
| `.null "HI"`                                        | the string and a terminating 0              |
| `.shift "HI"`                                       | the string, last byte with bit 7 set        |
| `.binary "file.bin"` / `.binary "file.bin", 2, 100` | a file's bytes / from offset 2, 100 of them |
| `.align 256`                                        | pad to the next multiple of 256             |

`.include` and `.binary` paths are relative to the file containing them. Asset data needs neither: the build places it and its labels are already defined.

## Text encodings

- **Raw** (the default, `.enc "none"`): bytes as typed. For KERNAL CHROUT (PETSCII) write letters in **upper case** in the source: `"HELLO"` is `$48 $45 ...`, which prints upper case; lower-case source letters become PETSCII graphics characters.
- **Screen codes** (`.enc "screen"`): for writing straight into screen RAM. Lower-case source letters become `$01-$1a`, which show as upper case in the default character set; `@` is `$00`; upper-case source letters become `$41-$5a` (graphics characters).
- A custom table: `.enc "mine"` then `.cdef "az", $01` maps a range; see the Overlay's `src/main.asm`.

`.enc` stays in force until the next `.enc`.

## Conditions, loops, macros

```
        .if SPEED > 1
        ...
        .elsif SPEED == 1
        ...
        .else
        ...
        .endif

        .for i := 0, i < 4, i += 1      ; unrolled: four copies
        lda table + i * 256,x
        .endfor

        .rept 3
        nop
        .endrept

pause   .macro                          ; define
        ldx #\1                         ; \1 is the first argument
-       dex
        bne -
        .endm
        #pause 5                        ; expand
```

Helpers: `len("abc")`, `format("%d", start)` (the BASIC stub uses it), `size(label)`.

## Placement and checks

| Directive                                       | Effect                                                                               |
| ----------------------------------------------- | ------------------------------------------------------------------------------------ |
| `* = $c000`                                     | assemble at `$c000`; a gap in the .prg is filled                                     |
| `.logical $c000` ... `.here`                    | assemble code to run at `$c000` while storing it here (copy it there before calling) |
| `.virtual $c000` ... `.endv`                    | define labels at `$c000` without emitting bytes (buffers in RAM)                     |
| `.page` ... `.endp`                             | error if the block crosses a 256-byte page (timed loops, tables read with `,x`)      |
| `.cerror * > $1fff, "code reaches the charset"` | fail the build when the condition holds                                              |
| `lda @w $12`                                    | force absolute addressing where zero page would be chosen                            |

## The BASIC stub every App starts with

```
        * = $0801
        .word (+), 10                   ; link to the next line, line number 10
        .null $9e, format("%d", start)  ; SYS <start>
+       .word 0                         ; end of the BASIC program
start   ...
```
