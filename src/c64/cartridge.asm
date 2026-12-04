; Boot routine for an App's Magic Desk cartridge (see c64/images.py).
;
; The Toolkit assembles this with LOAD, LENGTH and END defined, then appends
; the program's bytes (without their load address) right after it.  Bank 0 is
; at $8000 on reset; the program continues through banks 1, 2, ... at $8000.
; Writing a bank number to $de00 selects a bank; writing $80 switches the
; cartridge off.

        * = $8000
        .word cold, cold                ; cold and warm start vectors
        .byte $c3, $c2, $cd, $38, $30   ; "CBM80": the KERNAL jumps to cold

cold    sei
        ldx #$ff
        txs
        cld
        stx $d016
        jsr $fda3                       ; IOINIT
        jsr $fd50                       ; RAMTAS
        jsr $fd15                       ; RESTOR
        jsr $ff5b                       ; CINIT
        ldx #<$a000                     ; MEMTOP: RAMTAS stopped at the
        ldy #>$a000                     ; cartridge, which will be gone
        clc
        jsr $ff99
        jsr $e453                       ; BASIC vectors
        jsr $e3bf                       ; BASIC RAM
        ldx #copier_end - copier_image - 1
-       lda copier_image,x              ; the copier switches banks, so it
        sta copier,x                    ; runs from RAM
        dex
        bpl -
        jmp copier

copier_image
        .logical $0334
copier  lda #<payload
        sta $fb
        lda #>payload
        sta $fc
        lda #<LOAD
        sta $fd
        lda #>LOAD
        sta $fe
        lda #<LENGTH
        sta $22
        lda #>LENGTH
        sta $23
        ldx #0                          ; the current bank
        ldy #0
_copy   lda ($fb),y
        sta ($fd),y                     ; RAM, even under the cartridge
        inc $fd
        bne +
        inc $fe
+       inc $fb
        bne +
        inc $fc
        lda $fc
        cmp #$a0
        bne +
        lda #$80                        ; the end of a bank: on to the next
        sta $fc
        inx
        stx $de00
+       lda $22
        bne +
        dec $23
+       dec $22
        lda $22
        ora $23
        bne _copy
        lda #$80
        sta $de00                       ; cartridge off
        lda #<END                       ; the end of the BASIC program
        sta $2d
        lda #>END
        sta $2e
        cli
        jsr $a659                       ; CLR, with TXTPTR at the program
        jmp $a7ae                       ; RUN
        .endlogical
copier_end
        .cerror copier + (copier_end - copier_image) > $03fc, "the copier overflows the tape buffer"

payload                                 ; the program follows here
