; frames: a fixture App for the Session's frame, input and screen tests.
; Once a frame, as the raster enters line 256, it counts the frame in
; `frames`, copies CIA 1 port A (control port 2's joystick) to `joy` and
; stores the last key the KERNAL read, if any, in `key`.  Below the visible
; screen it changes the border colour, so every frame has one border colour
; and the next frame another; `mid_screen` runs halfway down the screen.

        * = $0801
        .word (+), 10                   ; BASIC: 10 SYS start
        .null $9e, format("%d", start)
+       .word 0

start
loop    bit $d011                       ; wait for raster lines 256 and up:
        bpl loop                        ; wide enough that the KERNAL's IRQ
                                        ; can't hide them
        inc frames
        lda $dc00
        sta joy
        jsr $ffe4                       ; GETIN: the next key, 0 if none
        beq +
        sta key
+
bottom  lda $d012                       ; wait for line 300, below the
        cmp #300 - 256                  ; visible screen
        bcc bottom
        inc $d020                       ; the next frame's border colour
top     bit $d011                       ; wait for the next frame
        bmi top
middle  lda $d012                       ; wait for line 150
        cmp #150
        bcc middle
mid_screen
        jmp loop

frames  .byte 0
joy     .byte 0
key     .byte 0
