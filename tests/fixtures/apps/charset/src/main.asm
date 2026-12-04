; charset: a fixture App that draws the level's map on screen using only the
; labels and constants the Asset pipeline generates.  The map and its colours
; are copied whole pages at a time to the screen ($0400) and colour RAM, so a
; 40x25 map fills the screen.

        * = $0801
        .word (+), 10                   ; BASIC: 10 SYS start
        .null $9e, format("%d", start)
+       .word 0

start   sei
        lda #level_background
        sta $d020
        sta $d021
        .if level_mode_bits             ; multicolour: the two shared colours
        lda #level_multicolour1
        sta $d022
        lda #level_multicolour2
        sta $d023
        .endif
        lda $d016
        and #%11101111
        ora #level_mode_bits            ; $10 in multicolour mode
        sta $d016
        lda #$10 | level_d018           ; screen at $0400, charset from the Layout
        sta $d018
        ldx #0
copy    .for page := 0, page < 4, page += 1
        lda level_map + page * 256,x
        sta $0400 + page * 256,x
        lda level_colours + page * 256,x
        sta $d800 + page * 256,x
        .endfor
        inx
        bne copy
done    jmp done
