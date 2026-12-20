; The music: a tune (music/<tune>.txt, made into `music` by tools/tables.py; `tunes` gives
; where each starts; `music` is in every map's bank, and one is always at MMU4) on channel 1, round and round, a step a tick from sound_tick. The title
; and each level play their own (play_tune); at boot, tune 0, the first level's. Each note sounds for its length less MUSIC_GAP
; ticks, so notes don't run into each other. Muted (the Sound button), it waits where it is.

MUSIC_LEVEL = 10                ; under the effects (0-31)
MUSIC_GAP = 2                   ; ticks of silence at the end of each note

; At boot: tune 0 from its first note, on the first tick, if the entry file has MUSIC_ON.
music_init:
        movw rr0, #0
        movw mus_pos, rr0
        mov r0, #1
        mov mus_t, r0
        mov r0, #MUSIC_ON
        mov mus_on, r0
        ret

; One tick of music. Uses r0-r5.
music_tick:
        mov r0, mus_on
        cmp r0, #0
        br z, .done
        mov r0, sfx_mute
        bbs r0, #0, .done
        mov r0, mus_t
        dec r0
        mov mus_t, r0
        br z, .next
        cmp r0, #MUSIC_GAP      ; the note's end: quiet
        br nz, .done
        bclr SGC, #1
        jmp chip_idle
.next:  movw rr2, mus_pos
        mov r0, music(rr2)
        cmp r0, #0
        br nz, .note
        mov r0, music + 1(rr2)  ; the end: round again, from the tune's start
        mov r1, music + 2(rr2)
        movw rr2, rr0
        mov r0, mus_loops
        inc r0
        mov mus_loops, r0
        mov r0, music(rr2)
.note:  mov mus_t, r0
        mov r4, music + 1(rr2)  ; its time constant
        mov r5, music + 2(rr2)
        addw rr2, #3
        movw mus_pos, rr2
        bclr SGC, #1            ; off while the time constant changes
        mov r0, r4
        or r0, r5
        br z, .rest
        mov SG1TH, r4
        mov SG1TL, r5
        mov SG1L, #MUSIC_LEVEL
        bset SGC, #1
        bset SGC, #7
.done:  ret
.rest:  jmp chip_idle

; Play tune r0 (by its number in `tunes`) from its first note, on the next tick (which
; ends the note playing). Uses r0-r3.
play_tune:
        clr r2
        mov r3, r0
        sll r3
        mov r0, tunes(rr2)
        mov r1, tunes + 1(rr2)
        movw mus_pos, rr0
        mov r0, #1
        mov mus_t, r0
        ret
