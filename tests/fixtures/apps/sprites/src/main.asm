; sprites: a fixture App that shows the ball sprite using only the labels and
; constants the Asset pipeline generates.

        * = $0801
        .word (+), 10                   ; BASIC: 10 SYS start
        .null $9e, format("%d", start)
+       .word 0

start   lda #ball_pointer               ; sprite 0 shows the ball's first frame
        sta $07f8
        lda #ball_colour
        sta $d027
        lda #100
        sta $d000
        sta $d001
        lda #1
        sta $d015
done    jmp done
