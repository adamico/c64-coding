; The Toolkit's sound-effect routine, assembled by `c64 build` for each
; sound-effect Asset group (c64.assets.sfx) at the group's Layout address.
; The build prefixes its labels with the group's name: `start` becomes
; sfx_start for a group named sfx.
;
; The build defines, before including this file:
;   VOICE   the voice an effect borrows: 0, 1 or 2 (voices 1-3)
;   MUSIC   1 when the group borrows the voice from a music group's player
; and after it the effects:
;   effects_lo, effects_hi   each effect's address, by effect number
;   each effect: control (waveform, gate off), attack/decay, sustain/release,
;   pulse width lo, hi, the step count n, then n frequencies (lo, hi), one a frame.
;
; Calling convention (the App's side):
;   start   A = the effect's number (a <group>_<effect> constant). Plays it
;           from its first step on the next update, cutting off any effect
;           still playing. Safe from main code or the interrupt. X, Y lost.
;   update  once a frame, from the raster interrupt, right after the music's
;           play routine. A, X, Y lost.
;   playing nonzero while an effect holds the voice
;
; With MUSIC, the build has retargeted the music player's SID writes to
; `shadow`, a copy of the SID's 25 write registers. update copies the shadow
; to the SID: all of it while no effect plays, all but the borrowed voice
; while one does, so the music's other voices keep playing and the borrowed
; one returns to the music on the frame after the effect's last step.
; Without MUSIC, the effect's voice is gated off when it ends, so it fades by
; the effect's release.

SID     = $d400
OWN     = SID + VOICE * 7              ; the borrowed voice

        .if MUSIC
shadow  .fill 25, 0                       ; starts a page: the player writes $xx00-$xx18
        .endif

start   php
        sei                             ; no update halfway through this
        tax
        lda effects_lo,x
        sta fetch+1
        lda effects_hi,x
        sta fetch+2
        ldx #0
-       jsr fetch                       ; the effect's header
        sta header,x
        inx
        cpx #6
        bne -
        lda header+5
        sta left
        lda #1
        sta playing
        sta fresh
        plp
        rts

update  lda left
        beq over
        jsr fetch                       ; this frame's frequency
        sta OWN+0
        jsr fetch
        sta OWN+1
        lda header+3
        sta OWN+2
        lda header+4
        sta OWN+3
        lda fresh                       ; first frame: gate off, so the
        beq +                           ; envelope starts again from attack
        lda #0
        sta fresh
        sta OWN+4
+       lda header+1
        sta OWN+5
        lda header+2
        sta OWN+6
        lda header+0
        ora #1                          ; gate on
        sta OWN+4
        dec left
        jmp copy

over    lda playing                     ; the frame after the last step
        beq copy
        lda #0
        sta playing
        .if !MUSIC
        lda header+0                    ; gate off: it fades by its release
        sta OWN+4
        .endif

copy
        .if MUSIC
        .for v := 0, v < 3, v += 1
        .if v == VOICE
        lda playing                     ; the borrowed voice stays the effect's
        bne +
        .endif
        .for r in [0, 1, 2, 3, 5, 6, 4]  ; control last, after the envelope
        lda shadow + v * 7 + r
        sta SID + v * 7 + r
        .endfor
        .if v == VOICE
+
        .endif
        .endfor
        .for r := 21, r < 25, r += 1    ; filter and volume
        lda shadow + r
        sta SID + r
        .endfor
        .endif
        rts

fetch   lda $ffff                       ; the next byte of the effect
        inc fetch+1
        bne +
        inc fetch+2
+       rts

header  .fill 6, 0
left    .byte 0                         ; steps still to play
playing .byte 0
fresh   .byte 0
