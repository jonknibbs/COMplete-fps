; The title screen and the levels. The release cart (MENU 1) starts on the title: the
; game's name and its levels (LEVELS in tools/tables.py), a cursor on the one chosen. Up and
; Down choose, A plays it. Below the levels, EXTRA RAM: A turns it on or off (src/xram.s);
; then 2 PLAYERS: A links to another console (src/coop.s), with EXTRA RAM on. A at a level's exit (an 'X' wall, src/doors.s) plays the next,
; and after the last, the title again. Menu, while playing, goes back to the title. The
; title and each level have their own tune (LEVELS, music/).
;
; With CARDS (the game; test carts have 0), each level starts with its card (mode 4: its
; number and name) for CARD_TICKS or until A; and its exit shows the intermission (mode 5:
; the monsters killed of the map's, its pickups taken of them, the level's time) until A,
; then the next level's card, or the title after the last. Neither has an image bank of its
; own (the cart is full): `board` puts each together from pieces in the notices' spare rows
; (tools/tables.py: BLOCK_ROW) and the HUD's digits. In co-op they run in the steps, either
; player's A going on (src/coop.s). Menu goes back to the title from either.
;
; `mode` is 1 on the title, 0 playing; `level` the level chosen or played. Each level's map
; is a bank of its own (`levels`), mapped at MMU4, and says where the player starts
; (MAP_START); restart puts them there again when their health runs out.

CARD_TICKS = 120                ; ticks a level's card shows (2 seconds) unless A goes on first

; One tick on the title (or a card, or the intermission). Uses r0-r9.
title_tick:
        mov r0, mode
        cmp r0, #4
        br c, .menu
        mov r0, coop            ; a card or the intermission: in co-op, in steps
        cmp r0, #0
        jmp z, card_tick
        jmp coop_update
.menu:  cmp r0, #2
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
        cmp r0, #4
        jmp z, card_draw
        jmp nc, inter_draw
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
        .if CARDS
        mov r0, #CARD_TICKS     ; its card first
        mov card_t, r0
        mov r0, #4
        .else
        clr r0
        .endif
        mov mode, r0
        movw rr0, #0            ; its time from 0:00
        movw ltime, rr0
        mov ltime_t, r0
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

; A at the exit: the level is done, with a fanfare; the intermission (or with no CARDS, on
; at once). Uses r0-r7.
finish: mov r0, #SFX_EXIT
        call play_sfx
        mov r0, coop            ; co-op: both go on after the step (src/coop.s)
        cmp r0, #0
        br z, .next
        mov next_lvl, r0
        ret
.next:
        .if CARDS
        mov r0, #5
        mov mode, r0
        ret
        .endif
; On to the next level, or after the last, the title with the first chosen. Uses r0-r9.
next_level:
        mov r0, coop
        cmp r0, #0
        jmp nz, coop_next
        mov r0, level
        inc r0
        cmp r0, #LEVEL_N
        br nc, .end
        mov level, r0
        jmp play_level
.end:   clr r0
        mov level, r0
        jmp to_title

; ----------------------------------------------------------------- the card, the intermission
; One tick of a card or the intermission, alone (co-op's step runs `card_go` itself, either
; player's buttons: src/coop.s). Menu: the title. Uses r0-r9.
card_tick:
        call read_input
        mov r0, quit
        cmp r0, #0
        jmp nz, to_title
        mov r0, pad_new
        call card_go
        jmp sound_tick

; A step of the card or the intermission, r0 the buttons pressed in it: the card goes on to
; play after CARD_TICKS steps or at A, the intermission to the next level at A. Uses r0-r9.
card_go:
        mov r1, mode
        cmp r1, #4
        br nz, .inter
        mov r1, card_t
        dec r1
        mov card_t, r1
        br z, .play
        bbc r0, #PAD_A, .r
.play:  clr r0                  ; play: neither page's view is known
        mov mode, r0
        jmp forget
.inter: bbc r0, #PAD_A, .r
        jmp next_level
.r:     ret

; A tick of the level's time (the intermission shows it). Uses r0-r1.
TIME_MAX = 99 * 60 + 59         ; it stops at 99:59 (seconds)
clock:  mov r0, ltime_t
        inc r0
        cmp r0, #60
        br c, .t
        movw rr0, ltime
        cmpw rr0, #TIME_MAX
        br nc, .max
        incw rr0
        movw ltime, rr0
.max:   clr r0
.t:     mov ltime_t, r0
        ret

; Draw the card: "LEVEL" and the level's number, its name, "A:PLAY". Uses r0-r9.
card_draw:
        mov r8, #NOTICE_LINK
        call board
        mov r7, #CARD_NAME_ROW
        call name
        mov r0, level
        inc r0
        mov r6, #CARD_NUM_X
        mov r7, #CARD_NUM_ROW
        mov r8, #2
        jmp num

; Draw the intermission: the level's name, "COMPLETE", the monsters killed of the map's,
; its pickups taken of them, the time, "A:GO ON". Uses r0-r9.
inter_draw:
        mov r8, #NOTICE_ERASE
        call board
        mov r7, #INTER_NAME_ROW
        call name
        clr r0                  ; the monsters killed (their health 0)
        clr r2                  ; rr2 = k
        clr r3
.mon:   mov r1, nmon
        cmp r3, r1
        br z, .kills
        mov r4, mhp(rr2)
        and r4, #$7F
        br nz, .live
        inc r0
.live:  inc r3
        br .mon
.kills: mov r7, #STAT_ROW
        call pair
        clr r8                  ; the pickups (r0) and those taken (r8)
        clr r0
        clr r9                  ; r9 = k, rr4 = 3k: its entry in the map's list
        clr r4
        clr r5
.th:    mov r1, GAME_MAP + MAP_THINGS
        cmp r9, r1
        br z, .items
        mov r1, GAME_MAP + MAP_THINGS + 3(rr4)
        cmp r1, #PICK_TYPE
        br c, .next             ; scenery
        inc r0
        call bit_of
        mov r6, taken(rr2)
        and r6, r1
        br z, .next
        inc r8
.next:  add r5, #3
        inc r9
        br .th
.items: mov r1, r0
        mov r0, r8
        mov r7, #STAT_ROW + STAT_STEP
        call pair
        movw rr0, ltime         ; the time: minutes, then seconds
        clr r2
        mov r3, #60
        div rr0, rr2            ; (the remainder in r2)
        push r2
        mov r0, r1
        mov r6, #STAT_A
        mov r7, #STAT_ROW + 2 * STAT_STEP
        clr r8
        call num
        pop r0
        mov r6, #STAT_B
        mov r7, #STAT_ROW + 2 * STAT_STEP
        mov r8, #1
        jmp num

; Number r0 of r1, a count's row r7: r0 before the slash, r1 after it. Uses r0-r9.
pair:   push r1
        push r7
        mov r6, #STAT_A
        clr r8
        call num
        pop r7
        pop r0
        mov r6, #STAT_B
        mov r8, #2
        jmp num                 ; (src/hud.s)

; The level's name (NOTICE_INFO's, 3 times the font, centred) at screen row r7. Uses r0-r7.
name:   mov DMBR, #NOTICE_INFO
        clr r0
        mov r1, level
        mult rr0, #NAME_STEP
        mov r3, r1
        add r3, #BLOCK_ROW
        mov r5, #NAME_STEP - 1
        jmp wide

; A card's or the intermission's screen: the title's brick above and below, between them
; the block from image bank r8's spare rows (at BOARD_ROW), plain above and below it (the
; title image's spare rows are). Uses r0-r7.
board:  mov DMBR, #TITLE_IMAGE
        clr r3                  ; the brick above
        mov r5, #TEX_H - 1
        clr r7
        call wide
        mov r3, #SCREEN_H - TEX_H       ; and below
        mov r7, r3
        call wide
        mov r3, #BLOCK_ROW      ; plain down to the block
        mov r5, #BOARD_ROW - TEX_H - 1
        mov r7, #TEX_H
        call wide
        mov r3, #BLOCK_ROW      ; and after it
        mov r5, #SCREEN_H - TEX_H - BOARD_ROW - BOARD_H - 1
        mov r7, #BOARD_ROW + BOARD_H
        call wide
        mov DMBR, r8            ; the block
        mov r3, #BLOCK_ROW
        mov r5, #BOARD_H - 1
        mov r7, #BOARD_ROW
        jmp wide                ; (src/hud.s)
