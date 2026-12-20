; The title screen and the levels. The release cart (MENU 1) starts on the title: the
; game's name and its levels (LEVELS in tools/tables.py), a cursor on the one chosen. Up and
; Down choose, A plays it. Below the levels, EXTRA RAM: A turns it on or off (src/xram.s);
; then 2 PLAYERS: A links to another console (src/coop.s), with EXTRA RAM on. A at a level's exit (an 'X' wall, src/doors.s) plays the next,
; and after the last, the title again. Menu, while playing, goes back to the title. The
; title and each level have their own tune (LEVELS, music/).
;
; `mode` is 1 on the title, 0 playing; `level` the level chosen or played. Each level's map
; is a bank of its own (`levels`), mapped at MMU4, and says where the player starts
; (MAP_START); restart puts them there again when their health runs out.

; One tick on the title. Uses r0-r9.
title_tick:
        mov r0, mode
        cmp r0, #2
        jmp z, notice_tick
        jmp nc, link_tick       ; mode 3: waiting for the other console (src/coop.s)
        call read_input
        clr r0                  ; Menu does nothing here
        mov quit, r0
        mov r0, pad_new
        mov r1, level
        bbc r0, #PAD_UP, .down
        cmp r1, #0
        br z, .down             ; (the first stays chosen)
        dec r1
.down:  bbc r0, #PAD_DOWN, .set
        cmp r1, #TITLE_ROWS - 1
        br z, .set
        inc r1
.set:   mov r2, level
        mov level, r1
        cmp r1, r2
        br z, .a
        push r0
        mov r0, #SFX_CLICK      ; moved
        call play_sfx
        pop r0
.a:     bbc r0, #PAD_A, .snd
        cmp r1, #LEVEL_N        ; a level, EXTRA RAM's row, or 2 PLAYERS
        br z, .xram
        br nc, .link
        call play_level
        br .snd
.xram:  call xram_toggle
        br .snd
.link:  call link_start
.snd:   jmp sound_tick

; Draw the title on the back page, all of it, then the cursor at the level chosen. Uses
; r0-r7.
title_draw:
        mov r0, mode
        cmp r0, #2
        jmp z, notice_draw
        jmp nc, link_draw
        mov DMBR, #TITLE_IMAGE
        clr r2                  ; the screen: lines 0-199, rows 0-159
        clr r3
        mov r4, #SCREEN_W - 1
        mov r5, #SCREEN_H - 1
        clr r6
        clr r7
        call image
        mov DMBR, #TITLE_IMAGE  ; the cursor, at row TITLE_LIST_ROW + TITLE_LIST_STEP * level
        clr r0
        mov r1, level
        mult rr0, #TITLE_LIST_STEP
        mov r7, r1
        add r7, #TITLE_LIST_ROW
        mov r2, #TITLE_CURSOR_LINE
        clr r3
        mov r4, #TITLE_CURSOR_W - 1
        mov r5, #TITLE_CURSOR_H - 1
        mov r6, #TITLE_CURSOR_X
        call image
        mov DMBR, #TITLE_IMAGE  ; EXTRA RAM's word: OFF, or ON
        mov r2, #TITLE_WORD_LINE
        clr r3
        mov r0, xram
        cmp r0, #0
        br z, .word
        mov r3, #12
.word:  mov r4, #TITLE_WORD_W - 1
        mov r5, #9
        mov r6, #TITLE_WORD_X
        mov r7, #TITLE_LIST_ROW + TITLE_LIST_STEP * LEVEL_N
        jmp image

; Play level `level`: map its bank at MMU4, play its tune, put the player at its start,
; and start it (restart); neither page's view is known. Uses r0-r7.
play_level:
        clr r2
        mov r3, level
        sll r3
        mov r0, levels(rr2)
        mov MMU4, r0
        mov r0, levels + 1(rr2)
        call play_tune
        clr r0
        mov mode, r0
        mov r0, GAME_MAP + MAP_START    ; x and y cells, at their middles
        mov r1, #$80
        movw start_x, rr0
        mov r0, GAME_MAP + MAP_START + 1
        movw start_y, rr0
        mov r0, GAME_MAP + MAP_START + 2
        mov start_a, r0
        call restart
        jmp forget

; Back to the title, and its tune. Uses r0-r3.
to_title:
        mov r0, #1
        mov mode, r0
        mov r0, #TITLE_TUNE
        jmp play_tune

; A at the exit: the level is done, with a fanfare; on to the next, or after the last, the
; title with the first chosen. Uses r0-r7.
finish: mov r0, #SFX_EXIT
        call play_sfx
        mov r0, coop            ; co-op: both go on after the step (src/coop.s)
        cmp r0, #0
        br z, .next
        mov next_lvl, r0
        ret
.next:
        mov r0, level
        inc r0
        cmp r0, #LEVEL_N
        br nc, .end
        mov level, r0
        jmp play_level
.end:   clr r0
        mov level, r0
        jmp to_title
