; The music: music/theme.txt (made into `music` by tools/tables.py) on channel 1, round and
; round, a step a tick from sound_tick. Each note sounds for its length less MUSIC_GAP
; ticks, so notes don't run into each other. Muted (the Sound button), it waits where it is.

MUSIC_LEVEL = 10                ; under the effects (0-31)
MUSIC_GAP = 2                   ; ticks of silence at the end of each note

; At boot: from the first note, on the first tick, if the entry file has MUSIC_ON.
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
        movw rr2, #0            ; the end: round again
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
