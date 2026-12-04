; A fresh App: clears the screen, writes a greeting and counts the characters
; it drew in `drawn`, then waits at `done` forever.

        * = $0801
        .word (+), 10                   ; BASIC: 10 SYS start
        .null $9e, format("%d", start)
+       .word 0

        .enc "screencodes"              ; text below is in screen codes:
        .cdef " ?", $20                 ; space to "?" keep their codes,
        .cdef "az", $01                 ; letters start at 1 (uppercase glyphs)

start   lda #$15                        ; the uppercase character set
        sta $d018
        lda #0                          ; black border and background
        sta $d020
        sta $d021
        lda #5                          ; green text
        sta $0286
        jsr $e544                       ; KERNAL: clear the screen
        ldx #0
-       lda greeting,x
        beq +
        sta $0400 + 12 * 40 + 13,x     ; row 12, column 13
        lda #5
        sta $d800 + 12 * 40 + 13,x
        inx
        bne -
+       stx drawn
done    jmp done                        ; the main loop

greeting .null "hello, c64!"
drawn    .byte 0
