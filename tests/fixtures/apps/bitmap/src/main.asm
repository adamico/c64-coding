; bitmap: a fixture App that shows the title bitmap using only the labels and
; constants the Asset pipeline generates.  It works for either mode.

        * = $0801
        .word (+), 10                   ; BASIC: 10 SYS start
        .null $9e, format("%d", start)
+       .word 0

start   sei
        lda #title_background
        sta $d020
        sta $d021
        .if title_multicolour           ; hires bitmaps have no colour RAM data
        ldx #0                          ; colour RAM: 1000 bytes, 4 pages of 250
-       lda title_colours,x
        sta $d800,x
        lda title_colours+250,x
        sta $d800+250,x
        lda title_colours+500,x
        sta $d800+500,x
        lda title_colours+750,x
        sta $d800+750,x
        inx
        cpx #250
        bne -
        .endif
        lda #title_d018
        sta $d018
        lda #$c8 | (title_multicolour << 4)
        sta $d016
        lda #$3b                        ; bitmap mode, screen on, 25 rows
        sta $d011
shown   jmp shown
