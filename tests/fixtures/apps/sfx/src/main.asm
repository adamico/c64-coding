; sfx: a fixture App that plays a .sid Asset and triggers sound effects,
; using only the labels and constants the Asset pipeline generates.
; A Scenario requests an effect by writing its number to `request`.

WITH_MUSIC = 1                              ; 0: no music, the effects alone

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
        .if WITH_MUSIC
        lda #tune_start_song            ; start the tune's default song
        jsr tune_init
        .else
        lda #$0f                        ; volume up for the effects alone
        sta $d418
        .endif
        cli
wait    lda request                     ; game code: trigger a requested effect
        bmi wait
        ldx #$ff
        stx request
        jsr sfx_start                   ; A = the effect's number (sfx_jump, sfx_hit)
        jmp wait

irq     inc $d019
        .if WITH_MUSIC
        jsr tune_play                   ; once a frame...
        .endif
        jsr sfx_update                  ; ...then the effects
        inc plays
played  jmp $ea81

plays   .byte 0
request .byte $ff
effects .byte sfx_jump, sfx_hit         ; the effects' numbers, for the Scenarios
