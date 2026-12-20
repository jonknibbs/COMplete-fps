; The HUD: a bar of HUD_H rows under the view, with the map (a pixel a cell, the player a
; white dot), the way the player faces (N, NE, E ...), their health (a bar HP_MAX pixels
; long), their rounds (an icon and two digits), a key's icon when they hold one, and "A:OPEN"
; when a shut door is in the cell ahead ("LOCKED" if it is locked and they have no key), in
; the rounds' place. Every part is a piece of one image bank (HUD_IMAGE, made by
; tools/tables.py), copied to the back page when what it shows differs from what that page
; holds (`hud0`, `hud1`: the heading, the prompt, the player's cell, the health, the rounds,
; the keys; $FF: not drawn yet).

; What the HUD shows now, into hud_dir (0 east, 1 south-east ... 6 north, 7 north-east;
; with fps_on, $80 + the frame rate instead), hud_door (1: show the prompt, 2: "LOCKED", a
; locked door and no key, 3: "A:EXIT", the exit ahead) and hud_cell (the
; player's cell, y * 16 + x).
hud_state:
        mov r0, ticks           ; a second since the last count: the frames drawn in it
        mov r1, fps_t
        sub r0, r1
        cmp r0, #60
        br c, .head
        add r1, #60
        mov fps_t, r1
        mov r0, draws + 1
        mov r1, fps_d
        mov fps_d, r0
        sub r0, r1
        mov fps, r0
.head:  mov r0, pa              ; the nearest eighth: (pa + 16) / 32
        add r0, #16
        swap r0
        srl r0
        and r0, #7
        mov r1, fps_on
        cmp r1, #0
        br z, .dir
        mov r0, fps
        or r0, #$80
.dir:   mov hud_dir, r0
        mov r0, py
        swap r0
        mov r1, px
        or r0, r1
        mov hud_cell, r0
        mov r6, #3              ; the prompt: the exit ahead, "A:EXIT"
        call exit_ahead
        br z, .set
        clr r6                  ;   or a door ahead, shut or closing
        call door_ahead
        br z, .set
        mov r0, dmove(rr8)
        cmp r0, #1
        br z, .set              ; opening
        cmp r0, #2
        br z, .set              ; open
        mov r6, #1
        call lock_of            ; locked, and no key: "LOCKED"
        br z, .set
        mov r0, keys
        cmp r0, #0
        br nz, .set
        mov r6, #2
.set:   mov hud_door, r6
        ret

; Bring the back page's HUD up to date. Changes r10-r13.
hud:    movw rr12, #hud0
        mov r0, back_page
        cmp r0, #0
        br z, .page
        movw rr12, #hud1
.page:  mov r0, @rr12
        cmp r0, #$FF
        br nz, .dir
        clr r2                  ; never drawn: the bar, all of it
        mov r3, #HUD_BAR_ROW
        mov r4, #SCREEN_W - 1
        mov r5, #HUD_H - 1
        clr r6
        mov r7, #HUD_Y
        call blit
.dir:   mov r0, hud_dir
        mov r1, @rr12
        cmp r0, r1
        br z, .door
        mov @rr12, r0
        bbc r0, #7, .head
        and r0, #$7F            ; the frame rate, in the heading's place (from FPS_X, apart
        mov r6, #FPS_X          ;   from "HP")
        call digits
        br .door
.head:  push r0                 ; the frame rate's first columns blank, if it was there
        mov r1, #10
        mov r6, #FPS_X
        call digit
        pop r0
        clr r2                  ; heading d: lines DIR_W * d ..
        mov r3, r0
        mult rr2, #DIR_W
        mov r2, r3
        mov r3, #HUD_DIR_ROW
        mov r4, #DIR_W - 1
        mov r5, #HUD_H - 1
        mov r6, #DIR_X
        mov r7, #HUD_Y
        call blit
.door:  mov r0, hud_door
        mov r1, 1(rr12)
        cmp r0, r1
        br z, .cell
        mov 1(rr12), r0
        mov r3, #HUD_PROMPT_ROW
        mov r2, #PROMPT_W       ; the prompt at lines 0 .., "LOCKED" at 2 * PROMPT_W .., the
        cmp r0, #0              ;   rounds' place at PROMPT_W .., or "A:EXIT" at lines 0 ..
        br z, .off              ;   of HUD_EXIT_ROW
        clr r2
        cmp r0, #1
        br z, .off
        cmp r0, #3
        br z, .exit
        mov r2, #2 * PROMPT_W
        br .off
.exit:  mov r3, #HUD_EXIT_ROW
.off:   mov r4, #PROMPT_W - 1
        mov r5, #HUD_H - 1
        mov r6, #PROMPT_X
        mov r7, #HUD_Y
        call blit
        mov r0, #$FF            ; the count and key, under it or not, to draw again
        mov 4(rr12), r0
        mov 5(rr12), r0
.cell:  mov r0, hud_cell
        mov r1, 2(rr12)
        cmp r0, r1
        br z, .hp
        mov 2(rr12), r0
        mov r2, GAME_MAP + MAP_MINI ; the map, which also covers the old dot
        mov r3, #HUD_MINI_ROW
        mov r4, #15
        mov r5, #15
        mov r6, #MINI_X
        mov r7, #HUD_Y
        call blit
        mov r0, 2(rr12)         ; the dot: column MINI_X + x, row HUD_Y + y
        mov r6, r0
        and r6, #$0F
        add r6, #MINI_X
        mov r7, r0
        swap r7
        and r7, #$0F
        add r7, #HUD_Y
        clr r2
        mov r3, #HUD_DOT_ROW
        clr r4
        clr r5
        call blit
.hp:    mov r0, hp
        mov r1, 3(rr12)
        cmp r0, r1
        br z, .ammo
        mov 3(rr12), r0
        mov r2, #HP_MAX         ; the bar from line HP_MAX - hp: hp full, the rest empty
        sub r2, r0
        mov r3, #HUD_HP_ROW
        mov r4, #HP_MAX - 1
        mov r5, #HUD_H - 1
        mov r6, #HP_X
        mov r7, #HUD_Y
        call blit
.ammo:  mov r0, hud_door        ; the rounds and key, unless the prompt is there
        cmp r0, #0
        jmp nz, .done
        mov r0, ammo
        mov r1, 4(rr12)
        cmp r0, r1
        br z, .key
        mov 4(rr12), r0
        mov r6, #AMMO_X
        call digits
.key:   mov r0, keys            ; the key's icon, or none
        mov r1, 5(rr12)
        cmp r0, r1
        br z, .done
        mov 5(rr12), r0
        mov r2, #HUD_KEY_LINE + 16
        cmp r0, #0
        br z, .k
        mov r2, #HUD_KEY_LINE
.k:     mov r3, #HUD_DIGIT_ROW
        mov r4, #15
        mov r5, #HUD_H - 1
        mov r6, #KEY_X
        mov r7, #HUD_Y
        call blit
.done:  ret

; Number r0 (0-99) as two digits from screen column r6 of the HUD, the tens blank under
; 10. Uses r0-r7.
FPS_X = DIR_X - 4
        .if FPS_X < MINI_X + 16
        .error "the frame rate over the map"
        .endif

digits: clr r1                  ; r1 = tens, r0 = ones
.ten:   cmp r0, #10
        br c, .tens
        sub r0, #10
        inc r1
        br .ten
.tens:  push r0
        push r6
        cmp r1, #0
        br nz, .t
        mov r1, #10             ; none: the blank
.t:     call digit
        pop r6
        pop r1
        add r6, #12
        jmp digit

; Digit r1 (10: a blank) at screen column r6 of the HUD. Uses r2-r5, r7. `digit_at`: at
; screen row r7 (the card's and the intermission's numbers: src/title.s).
digit:  mov r7, #HUD_Y
digit_at:
        clr r2
        mov r3, r1
        mult rr2, #12
        mov r2, r3
        mov r3, #HUD_DIGIT_ROW
        mov r4, #11
        mov r5, #HUD_H - 1
        jmp blit

; Number r0 (0-99) in the HUD's digits at screen column r6, row r7: r8 0, two places, the
; tens left out under 10; 1, two places; 2, from r6, one digit under 10. Uses r0-r9.
num:    clr r1                  ; r1 = tens, r9 = ones
.ten:   cmp r0, #10
        br c, .ones
        sub r0, #10
        inc r1
        br .ten
.ones:  mov r9, r0
        cmp r1, #0
        br nz, .two
        cmp r8, #1
        br z, .two
        cmp r8, #2
        br z, .one
        add r6, #12             ; the tens' place left blank
        br .one
.two:   call .dig
        add r6, #12
.one:   mov r1, r9
.dig:   push r6
        push r7
        call digit_at
        pop r7
        pop r6
        ret

; The screen's width of image bank DMBR, from row r3, (r5 + 1) rows, to screen row r7.
; Uses r2-r7.
wide:   clr r2
        mov r4, #SCREEN_W - 1
        clr r6
        jmp image

; Copy (r4 + 1) columns by (r5 + 1) rows of the HUD image, from line r2, row r3, to the
; back page at column r6, row r7. Uses r3, r7. `image`: the same from image bank DMBR.
blit:   mov DMBR, #HUD_IMAGE
image:  mov DMY1, r2
        mov DMX1, r3
        mov DMDY, r4
        mov DMDX, r5
        mov DMY2, r6
        mov DMX2, r7
        mov DMPL, #PEN_LIGHT
        mov r3, back_page       ; DMVP bit 1: write VRAM page 1
        sll r3
        mov DMVP, r3
        mov r7, #DMC_OPAQUE
        jmp dma_go
