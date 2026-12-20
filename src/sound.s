; Sound effects: footsteps, a thud on walking into a wall, a door's slide and its clunk at
; either end, a shot, a monster hit, a monster's blow, a kill, a pickup taken, a click
; (no rounds, or the title's cursor moved), a rattle (a locked door) and a fanfare (a level
; done), on channels 0 (tones) and 2 (noise); the music (src/music.s) has channel 1.
; Each switches only its own channels on and off in SGC, and the chip (bit 7) goes off when
; none is on. One effect plays at a time: of those asked for (play_sfx), the highest wins,
; and replaces the one playing if it is as high. `sound_tick` runs once a tick, at the end
; of `update`: the Sound button mutes and unmutes, an effect asked for starts, and the one
; playing steps through its notes, a step a tick; then the music's tick.
;
; A note is 4 bytes: its length in ticks (bit 7: noise on channel 2, else a tone on channel
; 0, a sine), its time constant, high byte first (a tone of 5 MHz / (32 x (n - 1)) Hz; for
; noise its rate, a timbre), and its level (0-31). A length of 0 ends the effect.

SFX_STEP = 1                    ; a footstep, every STRIDE ticks of walking
SFX_BUMP = 2                    ; walked into a wall (or a shut door, or a sprite)
SFX_SLIDE = 3                   ; a door starts to open or to shut
SFX_CLUNK = 4                   ; a door stops: all the way open, or shut
SFX_SHOT = 5                    ; B: a shot
SFX_HIT = 6                     ; a monster hit
SFX_OUCH = 7                    ; a monster's blow
SFX_KILL = 8                    ; a monster dead
SFX_PICKUP = 9                  ; a pickup taken
SFX_CLICK = 10                  ; B with no rounds
SFX_LOCKED = 11                 ; A at a locked door, with no key
SFX_EXIT = 12                   ; A at the exit: the level done
STRIDE = 16                     ; ticks a footstep (about 4 a second)
SFX_NOISE = $80

; Ask for sound effect r0 (SFX_*): of those asked for in a tick, the highest plays. Keeps
; every register but r0.
play_sfx:
        push r1
        mov r1, coop            ; co-op: the other player's not heard (src/coop.s)
        cmp r1, #0
        br z, .heard
        mov r1, sfx_quiet
        cmp r1, #0
        br nz, .keep
.heard: mov r1, sfx_req
        cmp r0, r1
        br c, .keep
        mov sfx_req, r0
.keep:  pop r1
        ret

; At boot: the chip off, channel 0's wave a sine, channel 1's the music's.
sound_init:
        clr SGC
        clr r2
        mov r3, #SG0W0
        movw rr4, #sfx_wave
        mov r6, #16
.w:     mov r0, (rr4)+
        mov (rr2)+, r0
        dbnz r6, .w
        mov r3, #SG1W0
        movw rr4, #music_wave
        mov r6, #16
.w1:    mov r0, (rr4)+
        mov (rr2)+, r0
        dbnz r6, .w1
        jmp music_init

; Footsteps and bumps, from this tick's walk: Up or Down held and the player moved, a step
; every STRIDE ticks (from the first); held and not moved, a bump, once until they move or
; let go. ox, oy: the position before the walk.
footsteps:
        mov r0, pad
        and r0, #(1 << PAD_UP) | (1 << PAD_DOWN)
        br z, .still
        movw rr0, px
        movw rr2, ox
        cmpw rr0, rr2
        br nz, .moved
        movw rr0, py
        movw rr2, oy
        cmpw rr0, rr2
        br nz, .moved
        mov r0, blocked         ; stopped
        cmp r0, #0
        br nz, .done
        mov r0, #1
        mov blocked, r0
        mov r0, #SFX_BUMP
        jmp play_sfx
.moved: clr r0
        mov blocked, r0
        mov r0, stride
        inc r0
        mov stride, r0
        and r0, #STRIDE - 1
        cmp r0, #1
        br nz, .done
        mov r0, #SFX_STEP
        jmp play_sfx
.still: clr r0
        mov blocked, r0
        mov stride, r0
.done:  ret

; One tick of sound. Uses r0-r5.
sound_tick:
        call .fx
        jmp music_tick
.fx:
        mov r0, pad_new         ; Sound: mute or unmute, and stop what plays
        bbc r0, #PAD_SOUND, .req
        mov r0, sfx_mute
        xor r0, #1
        mov sfx_mute, r0
        call .off
        clr SGC                 ; and the music
.req:   mov r0, sfx_req
        cmp r0, #0
        br z, .step
        clr r1
        mov sfx_req, r1
        mov r1, sfx_mute
        bbs r1, #0, .step       ; muted: not played
        mov r1, sfx
        cmp r0, r1
        br c, .step             ; a higher one is playing
        mov sfx, r0
        clr r2
        mov r3, r0
        mov r0, sfx_played
        inc r0
        mov sfx_played, r0
        mov r0, sfx_start - 1(rr2)
        mov sfx_note, r0
        mov r0, #1              ; its first note now
        mov sfx_t, r0
.step:  mov r0, sfx
        cmp r0, #0
        br z, .end
        mov r0, sfx_t
        dec r0
        mov sfx_t, r0
        br nz, .end
        clr r2                  ; the next note
        mov r3, sfx_note
        mov r0, sfx_notes(rr2)
        cmp r0, #0
        br z, .off
        mov r1, r0
        and r1, #$7F
        mov sfx_t, r1
        mov r4, sfx_notes + 1(rr2)  ; r4, r5: its time constant
        mov r5, sfx_notes + 2(rr2)
        mov r1, sfx_notes + 3(rr2)  ; r1: its level
        add r3, #4
        mov sfx_note, r3
        bclr SGC, #0            ; the last note off, while the time constant changes
        bclr SGC, #2
        bbs r0, #7, .noise
        mov SG0TH, r4
        mov SG0TL, r5
        mov SG0L, r1
        bset SGC, #0            ; channel 0, and the chip
        bset SGC, #7
        ret
.noise: mov SG2TH, r4
        mov SG2TL, r5
        mov SG2L, r1
        bset SGC, #2            ; channel 2, and the chip
        bset SGC, #7
.end:   ret
.off:   bclr SGC, #0
        bclr SGC, #2
        clr r0
        mov sfx, r0
        jmp chip_idle

; The chip off when no channel is on. Uses r0.
chip_idle:
        mov r0, SGC
        and r0, #7
        br nz, .on
        clr SGC
.on:    ret

; Channel 0's wave: one period of a sine, 32 signed 4-bit steps (-8 to 7), the earlier step
; in each byte's low nibble (a square's odd harmonics make every note shrill).
sfx_wave:
        .db $20, $43, $65, $77, $77, $56, $34, $02, $DF, $BC, $9A, $88, $88, $A9, $CB, $FD

; Each effect's first note in sfx_notes (SFX_STEP first).
sfx_start:
        .db sfx_step - sfx_notes, sfx_bump - sfx_notes, sfx_slide - sfx_notes
        .db sfx_clunk - sfx_notes, sfx_shot - sfx_notes, sfx_hit - sfx_notes
        .db sfx_ouch - sfx_notes, sfx_kill - sfx_notes, sfx_pickup - sfx_notes
        .db sfx_click - sfx_notes, sfx_locked - sfx_notes, sfx_exit - sfx_notes
sfx_notes:
sfx_step:                       ; a soft scuff
        .db SFX_NOISE + 2, hi($700), lo($700), 8, 0
sfx_bump:                       ; a low thud: 110 Hz, falling
        .db 3, hi(1421), lo(1421), 26, 4, hi(1800), lo(1800), 20, 0
sfx_slide:                      ; a grind, as long as the door takes (32 ticks)
        .db SFX_NOISE + 4, hi($300), lo($300), 8, SFX_NOISE + 4, hi($480), lo($480), 7
        .db SFX_NOISE + 4, hi($300), lo($300), 8, SFX_NOISE + 4, hi($480), lo($480), 7
        .db SFX_NOISE + 4, hi($300), lo($300), 8, SFX_NOISE + 4, hi($480), lo($480), 7
        .db SFX_NOISE + 4, hi($300), lo($300), 8, SFX_NOISE + 4, hi($480), lo($480), 7, 0
sfx_clunk:                      ; a knock, then a low tone
        .db SFX_NOISE + 3, hi($900), lo($900), 16, 5, hi(1800), lo(1800), 22, 0
sfx_shot:                       ; a crack, then its tail
        .db SFX_NOISE + 2, hi($080), lo($080), 30, SFX_NOISE + 5, hi($200), lo($200), 14, 0
sfx_hit:                        ; a crack and a yelp
        .db SFX_NOISE + 2, hi($080), lo($080), 30, 3, hi(300), lo(300), 24, 3, hi(380), lo(380)
        .db 20, 0
sfx_ouch:                       ; a blow: a thump, a low tone falling
        .db SFX_NOISE + 2, hi($600), lo($600), 28, 4, hi(900), lo(900), 26, 6, hi(1300)
        .db lo(1300), 22, 0
sfx_kill:                       ; a crack, then a growl sinking away
        .db SFX_NOISE + 2, hi($080), lo($080), 30, 6, hi(1600), lo(1600), 24, 8, hi(2200)
        .db lo(2200), 18, 10, hi(3000), lo(3000), 12, 0
sfx_pickup:                     ; a chime rising: C5, F5, A5
        .db 3, hi(300), lo(300), 22, 3, hi(225), lo(225), 22, 6, hi(180), lo(180), 22, 0
sfx_click:                      ; a dry click
        .db SFX_NOISE + 1, hi($040), lo($040), 18, 0
sfx_locked:                     ; a rattle, then a low buzz
        .db SFX_NOISE + 2, hi($180), lo($180), 20, SFX_NOISE + 2, hi($280), lo($280), 16
        .db 6, hi(2400), lo(2400), 18, 0
sfx_exit:                       ; a fanfare: C5, E5, G5, C6
        .db 4, hi(300), lo(300), 22, 4, hi(238), lo(238), 22, 4, hi(200), lo(200), 22
        .db 12, hi(150), lo(150), 22, 0
sfx_notes_end:
        .if sfx_notes_end - sfx_notes > 256
        .error "sfx_notes: note offsets must fit a byte"
        .endif
