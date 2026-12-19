; RAM. Extended RAM F400-F7FF is the game's (E000-F3FF and F800- are the BIOS's). Labels
; here only name addresses: nothing is emitted. Tests read these by label (tools/peek.py,
; `ram = [...]` in tests/scenarios), so the status block comes first and stays put.

        .org $F400
ram_start:
; --- the status block: what the tests read
draws:       .ds 2              ; frames drawn and shown (word): ticks / draws = frame time
ticks:       .ds 1              ; counted by the Timer1 handler, 60 a second
done_ticks:  .ds 1              ; ticks the main loop has run the logic for
px:          .ds 2              ; the player: x, y in 8.8 fixed point (cell . fraction),
py:          .ds 2              ;   big-endian like every word
pa:          .ds 1              ;   and the angle, 256ths of a turn: 0 east, 64 south
heights:     .ds RAYS           ; the last cast, by ray: half-height (bits 0-6, 1-127), bit
                                ;   7 set for a y-side (east-west face, the dark shade)
texcols:     .ds RAYS           ;   and the texel column hit (bits 0-2) and the wall's type
                                ;   less 1 (bits 3-6)

; --- the loop
due:         .ds 1              ; ticks left to run this frame
back_page:   .ds 1              ; the VRAM page being drawn (0 or 1); the other is shown
pad:         .ds 1              ; buttons held (1 = pressed)
pad_new:     .ds 1              ; pressed since the last tick
tick_now:    .ds 1              ; the tick the logic is running
pads:        .ds PAD_RING       ; the buttons at each tick, by tick % PAD_RING (tick_irq)

; --- the cast (src/cast.s), set up each frame
pa8:         .ds 2              ; pa * 8: the view's centre in 2048ths of a turn
fx:          .ds 1              ; x's fraction, and 256 minus it (0 meaning 256)
fxn:         .ds 1
fy:          .ds 1              ; the same for y
fyn:         .ds 1
pidx:        .ds 1              ; the player's cell, y * 16 + x
cast_x:      .ds 2              ; the pose of the last cast (cast_x $FFFF: none yet)
cast_y:      .ds 2
cast_a:      .ds 1

; --- the drawing (src/view.s): what each VRAM page holds, by ray: `heights` bytes, then
; `texcols` bytes ($FF there: not known, draw the whole column)
drawn0:      .ds 2 * RAYS
drawn1:      .ds 2 * RAYS
ram_end:
        .if ram_end > $F800
        .error "out of the game's RAM (F400-F7FF)"
        .endif
