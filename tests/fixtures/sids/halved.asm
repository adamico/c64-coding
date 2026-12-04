; halved: a fixture .sid whose player builds an address in a way no
; relocator can follow: it keeps half its data's page and doubles it at run
; time.  Moved by whole pages, it would read the wrong memory, so `c64 build`
; must refuse it rather than ship a tune that plays wrongly.

        * = 0
        .text "PSID"
        .byte 0, 2, 0, $7c, 0, 0
        .byte >init, <init
        .byte >play, <play
        .byte 0, 1, 0, 1, 0, 0, 0, 0
        .fill 96
        .byte 0, $14, 0, 0, 0, 0
        .word $1000

        .logical $1000
init    lda #>volume / 2                ; half the page...
        asl a                           ; ...doubled
        sta $fc
        lda #<volume
        sta $fb
        rts

play    ldy #0
        lda ($fb),y
        sta $d418
        rts

volume  .byte $0f
        .here
