; music: a fixture App that plays a .sid Asset from a raster interrupt,
; using only the labels and constants the Asset pipeline generates.

        * = $0801
        .word (+), 10                   ; BASIC: 10 SYS start
        .null $9e, format("%d", start)
+       .word 0

start   sei
        lda #$7f                        ; no CIA 1 timer interrupts
        sta $dc0d
        lda $dc0d
        lda #<irq
        sta $0314
        lda #>irq
        sta $0315
        lda #250                        ; a raster interrupt on line 250
        sta $d012
        lda $d011
        and #$7f
        sta $d011
        lda #1
        sta $d01a
        lda #tune_start_song            ; start the tune's default song
        jsr tune_init
        cli
done    jmp done

irq     inc $d019
        jsr tune_play                   ; once a frame
        inc plays
played  jmp $ea81

plays   .byte 0
