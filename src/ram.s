; RAM. Extended RAM F400-F7FF is the game's (E000-F3FF and F800- are the BIOS's). Labels
; here only name addresses: nothing is emitted. Tests read these by label (tools/peek.py,
; `ram = [...]` in tests/scenarios), so the status block comes first and stays put.

        .org $F400
ram_start:
; --- the status block: what the tests read
draws:       .ds 2              ; frames drawn and shown (word): ticks / draws = frame time
ticks:       .ds 1              ; counted by the Timer1 handler, 60 a second
done_ticks:  .ds 1              ; ticks the main loop has run the logic for
phase:       .ds 1              ; the test scene's scroll (milestone 0)

; --- the loop
due:         .ds 1              ; ticks left to run this frame
back_page:   .ds 1              ; the VRAM page being drawn (0 or 1); the other is shown
pad:         .ds 1              ; buttons held (1 = pressed)
pad_new:     .ds 1              ; pressed since the last tick
ram_end:
        .if ram_end > $F800
        .error "out of the game's RAM (F400-F7FF)"
        .endif
