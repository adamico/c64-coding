; hello: a fixture App for the Toolkit's own tests.
; It records some machine state, stores 42 under a label, puts an "H" in the
; top-left corner of the screen and then counts in `ticks` forever.

        * = $0801
        .word (+), 10                   ; BASIC: 10 SYS start
        .null $9e, format("%d", start)
+       .word 0

start   lda $dc04                       ; CIA 1 timer A, low byte: depends on
        sta timer_at_start              ; exactly when the program started
        lda #42
        sta answer
        lda #8                          ; screen code for "H"
        sta $0400
done    inc ticks                       ; the main loop
        jmp done

answer          .byte 0
ticks           .byte 0
timer_at_start  .byte 0
