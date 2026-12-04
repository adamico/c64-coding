; tracker: a fixture .sid built like tracker output, for the music tests.
;
; Its player is small but uses the tricks real tracker players (GoatTracker 2,
; SID Factory II, JCH...) use and a relocator must follow:
;   - orderlist and pattern addresses split into lo/hi byte tables
;   - self-modifying code: a pattern's address stored into an operand
;   - commands dispatched by pushing an address from a table and RTS
;   - effects reached through JMP (vector), the vector set at run time
;   - an address loaded as an immediate pair (lda #< / lda #>) into zero page
;   - (zp),y reads through zero-page pointers
;   - note bytes whose values look like the tune's own page ($10)
; Two songs; init takes the song (0-based) in A, play runs once a frame.
; tests/sids.py assembles it with 64tass --nostart into a .sid file.

zp      = $fb                           ; orderlist pointer
arpptr  = $fd                           ; arpeggio table pointer

        * = 0                           ; the PSID v2 header, big-endian words
        .text "PSID"
        .byte 0, 2                      ; version
        .byte 0, $7c                    ; data offset
        .byte 0, 0                      ; load address: the data's first word
        .byte >init, <init
        .byte >play, <play
        .byte 0, 2                      ; songs
        .byte 0, 1                      ; start song (1-based)
        .byte 0, 0, 0, 0                ; speed: every song on the VBI
name    .text "Toolkit fixture tune"
        .fill 32 - (* - name)
author  .text "c64 Toolkit"
        .fill 32 - (* - author)
year    .text "2026"
        .fill 32 - (* - year)
        .byte 0, $14                    ; flags: PAL, 6581
        .byte 0, 0, 0, 0
        .word $1000                     ; load address

        .logical $1000
init    jmp minit
play    jmp mplay

minit   tax
        lda songoff,x                   ; songtbl index of the song's voice 0
        tay
        ldx #0
-       lda songtbllo,y
        sta orderlo,x
        lda songtblhi,y
        sta orderhi,x
        lda #0
        sta orderpos,x
        sta pattpos,x
        sta effect,x
        lda #1
        sta delay,x
        iny
        inx
        cpx #3
        bne -
        lda #<arptab                    ; an immediate address pair
        sta arpptr
        lda #>arptab
        sta arpptr+1
        lda #0
        sta frame
        lda #$08
        sta $d403                       ; voice 1 pulse width
        lda #$0f
        sta $d418
        rts

mplay   inc frame
        ldx #2
voice   dec delay,x
        bne +
        jsr newnote
+       ldy effect,x                    ; this voice's effect, through a vector
        lda efflo,y
        sta effvec
        lda effhi,y
        sta effvec+1
        jsr goeffect
        dex
        bpl voice
        rts

goeffect
        jmp (effvec)

newnote
-       lda orderlo,x                   ; the orderlist, through zero page
        sta zp
        lda orderhi,x
        sta zp+1
        ldy orderpos,x
        lda (zp),y
        cmp #$ff                        ; end: the next byte is the restart position
        bne +
        iny
        lda (zp),y
        sta orderpos,x
        tay
        lda (zp),y
+       tay
        lda patttbllo,y                 ; the pattern's address into getbyte's operand
        sta getbyte+1
        lda patttblhi,y
        sta getbyte+2
        ldy pattpos,x
        jsr getbyte
        cmp #$ff                        ; end of pattern: on to the next one
        bne +
        lda #0
        sta pattpos,x
        inc orderpos,x
        jmp -
+       sta note,x
        jsr getbyte
        sta command,x
        jsr getbyte
        sta delay,x
        tya
        sta pattpos,x
        ldy command,x                   ; the command: push its address - 1 and RTS
        lda cmdhi,y
        pha
        lda cmdlo,y
        pha
        rts                             ; the command returns to newnote's caller

getbyte lda $ffff,y
        iny
        rts

cmd_arp jsr cmd_note
        lda #1
        sta effect,x
        rts

cmd_slide
        jsr cmd_note
        lda #2
        sta effect,x
        rts

cmd_note
        lda #0
        sta effect,x
        ldy note,x
        beq gateoff                     ; note 0 is a rest
        lda freqhi,y
        pha
        lda freqlo,y
        ldy regoff,x
        sta $d400,y
        pla
        sta $d401,y
        lda instad,x
        sta $d405,y
        lda instsr,x
        sta $d406,y
        lda instwave,x
        sta $d404,y
        rts
gateoff ldy regoff,x
        lda instwave,x
        and #$fe
        sta $d404,y
        rts

eff_none
        rts

eff_arp lda frame
        and #3
        tay
        lda (arpptr),y
        clc
        adc note,x
        tay
        lda freqhi,y
        pha
        lda freqlo,y
        ldy regoff,x
        sta $d400,y
        pla
        sta $d401,y
        rts

eff_slide
        ldy regoff,x
        lda frame
        asl a
        sta $d400,y
        rts

cmdlo   .byte <(cmd_note - 1), <(cmd_arp - 1), <(cmd_slide - 1)
cmdhi   .byte >(cmd_note - 1), >(cmd_arp - 1), >(cmd_slide - 1)
efflo   .byte <eff_none, <eff_arp, <eff_slide
effhi   .byte >eff_none, >eff_arp, >eff_slide

regoff  .byte 0, 7, 14
instad  .byte $09, $0a, $00
instsr  .byte $a9, $00, $f0
instwave .byte $41, $21, $11
arptab  .byte 0, 4, 7, 12

freqlo
        .for n := 0, n < 48, n += 1
        .byte <int(268 * 2.0 ** (n / 12.0))
        .next
freqhi
        .for n := 0, n < 48, n += 1
        .byte >int(268 * 2.0 ** (n / 12.0))
        .next

songoff .byte 0, 3
songtbllo .byte <ord0a, <ord0b, <ord0c, <ord1a, <ord1b, <ord1c
songtblhi .byte >ord0a, >ord0b, >ord0c, >ord1a, >ord1b, >ord1c

; orderlists: pattern numbers, then $ff and the position to restart from
ord0a   .byte 0, 1, 0, 2, $ff, 1
ord0b   .byte 3, 3, 4, $ff, 0
ord0c   .byte 5, $ff, 0
ord1a   .byte 2, 1, $ff, 0
ord1b   .byte 4, 3, $ff, 1
ord1c   .byte 5, 5, 0, $ff, 2

patttbllo .byte <patt0, <patt1, <patt2, <patt3, <patt4, <patt5
patttblhi .byte >patt0, >patt1, >patt2, >patt3, >patt4, >patt5

; patterns: rows of note (0 = rest), command (0 note, 1 arpeggio, 2 slide)
; and duration in frames; $ff ends the pattern
patt0   .byte $10, 0, 3, $12, 0, 3, $14, 1, 6, $10, 0, 2, 0, 0, 2, $ff
patt1   .byte $15, 2, 4, $13, 0, 4, $11, 1, 4, $ff
patt2   .byte $17, 0, 2, $16, 0, 2, $15, 0, 2, $14, 2, 6, $ff
patt3   .byte $04, 0, 5, $07, 1, 5, $0b, 0, 4, 0, 0, 3, $ff
patt4   .byte $10, 1, 8, $0c, 0, 6, $ff
patt5   .byte $20, 0, 7, $1c, 2, 9, $22, 1, 5, 0, 0, 4, $ff

; the player's variables, one per voice
orderlo  .fill 3
orderhi  .fill 3
orderpos .fill 3
pattpos  .fill 3
delay    .fill 3
note     .fill 3
command  .fill 3
effect   .fill 3
effvec   .word 0
frame    .byte 0
        .here
