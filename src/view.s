; The view: one tick of logic (`update`: turning and walking) and one frame of drawing
; (`render`: cast the rays, then draw the columns that changed).

; ----------------------------------------------------------------- one tick of logic
; Left and Right turn TURN a tick; Up walks WALK forward, Down as far back; the player takes
; the pickups they reach (src/pickups.s); B shoots and the monsters move (src/monsters.s);
; A opens a door (src/doors.s), and the doors move; then the
; sound (src/sound.s). Health run out, the level starts again. C shows or hides the frame
; rate; Menu goes back to the title. On the title, its own tick (src/title.s).
;
; The tick is in phases: what each player does (`phase_a`, `phase_b`, `phase_c`) and what
; the world does between them (the monsters, the doors). What a player sees on its view
; (the monsters it wakes, the one B would hit) comes in as events (`events`), worked out
; before the tick from the last frame drawn: so in co-op each console sends its player's,
; and both run the same tick (src/coop.s).
update: mov r0, power           ; Power: the console off (src/xram.s)
        cmp r0, #0
        jmp nz, power_down
        mov r0, mode
        cmp r0, #0
        jmp nz, title_tick
        mov r0, coop            ; co-op: in steps, with the other console (src/coop.s)
        cmp r0, #0
        jmp nz, coop_update
        call read_input
        mov r0, quit            ; (the title's tick clears it)
        cmp r0, #0
        jmp nz, to_title
        call clock              ; the level's time (src/title.s)
        call events             ; what the player sees: the monsters to wake, B's target
        mov r0, ev_wake
        mov wake_all, r0
        call phase_a
        call monsters
        call phase_b
        call door_ticks
        call phase_c
        jmp sound_tick

; A player's turn, walk, pickups and shot (B: at ev_shot), and C (the frame rate). Uses
; r0-r9.
phase_a:
        mov r0, pad_new
        bbc r0, #PAD_C, .pose
        mov r0, coop            ; (only this console's player's C)
        cmp r0, #0
        br z, .fps
        mov r0, sfx_quiet
        cmp r0, #0
        br nz, .pose
.fps:   mov r0, fps_on
        xor r0, #1
        mov fps_on, r0
.pose:
        movw rr0, px            ; where the player was: footsteps or a bump
        movw ox, rr0
        movw rr0, py
        movw oy, rr0
        mov r0, pad
        bbc r0, #PAD_LEFT, .right
        mov r1, pa
        sub r1, #TURN
        mov pa, r1
.right: bbc r0, #PAD_RIGHT, .up
        mov r1, pa
        add r1, #TURN
        mov pa, r1
.up:    bbc r0, #PAD_UP, .down
        mov r1, pa
        call walk
.down:  mov r0, pad
        bbc r0, #PAD_DOWN, .take
        mov r1, pa
        add r1, #128            ; backwards
        call walk
.take:  call pickups
        jmp fire

; A player's A: the exit, or the door ahead (src/doors.s). Uses r0-r9.
phase_b:
        jmp door_use

; A player's footsteps; health run out, the level starts again. Uses r0-r9.
phase_c:
        call footsteps
        mov r0, hp
        cmp r0, #0
        br nz, .alive
        jmp dead                ; (src/coop.s)
.alive: ret

; Move the player one step towards angle r1: x by move_cos[r1], y by move_cos[r1 - 64].
; Each axis moves on its own, unless the point RADIUS ahead of the player on that axis is
; in a wall: so the player slides along a wall rather than stopping, and never comes
; within RADIUS of one head on. Nor within MON_REACH of a live monster on both axes.
walk:   clr r2
        mov r3, r1
        mov r5, move_cos(rr2)
        exts rr4                ; rr4 = x's step (signed 8.8)
        sub r3, #64
        mov r7, move_cos(rr2)
        exts rr6                ; rr6 = y's step
        cmpw rr4, #0
        br z, .y
        movw rr0, px
        addw rr0, rr4           ; the new x
        movw rr2, rr0
        bbs r4, #7, .xl
        addw rr2, #RADIUS       ; the point ahead of the player on x
        br .xp
.xl:    subw rr2, #RADIUS
.xp:    mov r3, py              ; in the player's row (r2: its column)
        call cell
        br nz, .y
        movw rr2, py
        call met
        br nz, .y
        movw px, rr0
.y:     cmpw rr6, #0
        br z, .done
        movw rr0, py
        addw rr0, rr6           ; the new y
        movw rr2, rr0
        bbs r6, #7, .yl
        addw rr2, #RADIUS
        br .yp
.yl:    subw rr2, #RADIUS
.yp:    mov r3, r2              ; the point's row, in the player's column
        mov r2, px
        call cell
        br nz, .done
        movw rr2, rr0
        movw rr0, px
        call met
        br nz, .done
        movw py, rr2
.done:  ret

; The map cell at column r2, row r3 (0-15) into r2, with Z set if it is empty (as walking
; sees it: a sprite's cell is solid, a door's only until it is all the way open). Uses rr8.
cell:   mov r9, r3
        swap r9
        or r9, r2
        clr r8
        mov r2, GAME_MAP + MAP_SOLID(rr8)
        bbs r2, #7, .door
        cmp r2, #0
        ret
.door:  and r2, #$7F
        mov r9, r2
        mov r2, dopen(rr8)
        cmp r2, #$FF
        ret

; ----------------------------------------------------------------- one frame
render: mov r0, mode
        cmp r0, #0
        jmp nz, title_draw      ; (or the notice: src/xram.s)
        pushw rr10
        pushw rr12
        pushw rr14
        call hud_state
        call coop_place         ; the other player, in co-op (src/coop.s)
        call cast
        call draw
        call coop_unplace
        call hud
        popw rr14
        popw rr12
        popw rr10
        ret

; Draw the back page's columns whose `heights` or `texcols` byte differs from what that
; page holds (`drawn0` or `drawn1`, the page's last frame, two frames ago). The strips hold
; only the rows the view shows of a wall: where the old wall was taller (or the column is
; not known), the ceiling and floor go first, one copy across each run of such columns
; (`fill_run`); then the DMA copies the ray's strip (2 columns: a wall of its half-height
; and type, its texel column) over the wall's rows, through the pen map PEN_DARK on the
; dark side. The ceiling and floor beyond both walls never change.
;
; Then the sprites, far to near, over the columns redrawn this frame: a view slot whose
; sprite moved or changed (its `sproj` and `sart` differ from its record, `sdrawn`) first
; marks its old and new columns not known on both pages, so they are redrawn whole: the
; other page, two frames behind, also had them marked the frame between. Changes r10-r15.
draw:   movw rr12, #drawn0
        mov r0, back_page
        cmp r0, #0
        br z, .page
        movw rr12, #drawn1
.page:  mov r0, dframe          ; this frame's mark for `fresh`
        inc r0
        mov dframe, r0
        clr r10                 ; r10 = the slot, r11 = 5 * it, rr14 = 4 * it
        clr r11
        movw rr14, #0
.spr:   cmp r10, #VIEW_SLOTS
        jmp z, .walls
        clr r8                  ; rr8 = its record (sdrawn)
        mov r9, r11
        mov r0, sproj(rr14)
        mov r1, sdrawn(rr8)
        cmp r0, r1
        br nz, .moved
        mov r0, sproj + 1(rr14)
        mov r1, sdrawn + 1(rr8)
        cmp r0, r1
        br nz, .moved
        mov r0, sproj + 2(rr14)
        mov r1, sdrawn + 2(rr8)
        cmp r0, r1
        br nz, .moved
        mov r0, sproj + 3(rr14)
        mov r1, sdrawn + 3(rr8)
        cmp r0, r1
        br nz, .moved
        clr r6
        mov r7, r10
        mov r0, sart(rr6)
        mov r1, sdrawn + 4(rr8)
        cmp r0, r1
        jmp z, .same
.moved: mov r0, sdrawn(rr8)     ; where it was
        cmp r0, #0
        br z, .now
        mov r2, sdrawn + 1(rr8)
        mov r3, sdrawn + 2(rr8)
        call unknown2
.now:   mov r0, sproj(rr14)     ; where it is
        mov sdrawn(rr8), r0
        cmp r0, #0
        br z, .rest
        mov r2, sproj + 1(rr14)
        mov r3, sproj + 2(rr14)
        call unknown2
.rest:  mov r0, sproj + 1(rr14)
        mov sdrawn + 1(rr8), r0
        mov r0, sproj + 2(rr14)
        mov sdrawn + 2(rr8), r0
        mov r0, sproj + 3(rr14)
        mov sdrawn + 3(rr8), r0
        clr r6
        mov r7, r10
        mov r0, sart(rr6)
        mov sdrawn + 4(rr8), r0
.same:  inc r10
        add r11, #5
        add r15, #4
        jmp .spr
.walls: clr r4                  ; the gun: its frame changed on this page? (rr4: the page)
        mov r5, back_page
        clr r1                  ; r1 = its frame now
        mov r0, gun
        cmp r0, #0
        br z, .held
        inc r1
.held:  mov r0, gun_pg(rr4)
        cmp r0, r1
        br z, .walls1
        mov gun_pg(rr4), r1
        mov r2, #GUN_RAY        ; then its columns are drawn whole
        mov r3, #GUN_RAY + GUN_RAYS
        call unknown
.walls1:
        movw rr10, #0           ; rr10 = the ray
        clr r9                  ; r9 = the first column after the ceiling and floor filled
        mov r0, back_page       ; r15 = DMVP: bit 1, write VRAM page 1
        sll r0
        mov r15, r0
.col:   mov r0, heights(rr10)   ; r0, r1: what to draw; r2, r3: what the page holds
        mov r1, texcols(rr10)
        mov r2, @rr12
        mov r3, RAYS(rr12)
        cmp r0, r2
        br nz, .new
        cmp r1, r3
        jmp z, .next
.new:   mov r6, r0              ; r6 = the half-height on the view, n = min(h, MAX_HALF)
        and r6, #$7F
        cmp r6, #MAX_HALF + 1
        br c, .n
        mov r6, #MAX_HALF
.n:     cmp r11, r9             ; first the ceiling and floor where the old wall was taller,
        br c, .rec              ;   for the run of such columns from here (unless done): it
        cmp r6, #MAX_HALF       ;   shrinks when n < MAX_HALF and n < the old (not known: any)
        br z, .rec
        cmp r3, #$FF
        br z, .fill
        and r2, #$7F
        cmp r6, r2
        br nc, .rec
.fill:  call fill_run
.rec:   mov r4, dframe          ; redrawn: sprites go over it
        mov fresh(rr10), r4
        mov @rr12, r0
        mov RAYS(rr12), r1
        mov r7, r11
        sll r7
        mov DMY2, r7            ; to screen columns 2i, 2i+1
        clr r4                  ; then the wall: its type's record in wall_draw (2 bytes a
        mov r5, r1              ;   type), rr4 = 2 * (type - 1)
        srl r5
        srl r5
        and r5, #$3E
        mov r7, wall_draw(rr4)  ; its pen map: the light side's,
        bbc r0, #7, .light
        mov r7, wall_draw + 1(rr4)  ;   or the dark side's (a texture's: each pen one darker)
.light: mov DMPL, r7
        mov r5, r1              ; its strips: its column's (rr4 = the texcols byte; col_bank
        clr r2                  ;   and col_line, in the map's bank), half-height h's in
        mov r3, r0              ;   them (strip_bank, strip_line, strip_row)
        and r3, #$7F            ; rr2 = h
        mov r7, strip_bank(rr2)
        add r7, col_bank(rr4)
        mov DMBR, r7
        mov r7, strip_line(rr2)
        or r7, col_line(rr4)
        mov DMY1, r7
        mov r4, strip_row(rr2)
        mov r2, #HORIZON        ; rows HORIZON - n .. HORIZON + n (as `copy` does, here for speed)
        sub r2, r6
        mov DMX2, r2
        mov DMX1, r4
        mov r3, r6
        sll r3
        dec r3
        mov DMDX, r3
        mov DMDY, #RAY_W - 1
        mov DMVP, r15
        di                      ; (as dma_go)
        push IE0
        mov IE0, #IE0_DMA
        clr IE1
        mov DMC, #DMC_OPAQUE
        halt
        bclr IR0, #7
        mov IE1, #IE1_RUN
        pop IE0
        ei
.next:  incw rr12
        inc r11
        cmp r11, #RAYS
        jmp nz, .col
        call sprites
        jmp gun_draw

; From column r11 (the page's record at rr12), while columns changed and shrink, fill the
; rows the tallest old wall among them took with the ceiling and floor: one copy across
; them all, from BG_IMAGE (its lines are the screen's columns). r9 = the column after them.
; Their walls follow, one by one. Uses r2-r5, r7, r8.
fill_run:
        push r0
        push r1
        push r6
        pushw rr12
        clr r8                  ; the tallest old half-height
        movw rr4, rr10          ; column j
.scan:  cmp r5, #RAYS
        br z, .end
        mov r0, heights(rr4)
        mov r2, @rr12
        mov r3, RAYS(rr12)
        cmp r0, r2
        br nz, .ch
        mov r1, texcols(rr4)
        cmp r1, r3
        br z, .end              ; unchanged
.ch:    mov r6, r0              ; shrinks? (as `draw` tests it)
        and r6, #$7F
        cmp r6, #MAX_HALF
        br nc, .end
        cmp r3, #$FF
        br nz, .k
        mov r2, #MAX_HALF
.k:     and r2, #$7F
        cmp r6, r2
        br nc, .end
        cmp r8, r2
        br nc, .max
        mov r8, r2
.max:   inc r5
        incw rr12
        br .scan
.end:   popw rr12
        mov r9, r5
        cmp r8, #MAX_HALF + 1   ; o: at most the view's
        br c, .o
        mov r8, #MAX_HALF
.o:
        mov DMBR, #BG_IMAGE
        mov r7, r11             ; columns 2i .. 2j - 1
        sll r7
        mov DMY1, r7
        mov DMY2, r7
        mov r3, r9
        sub r3, r11
        sll r3
        dec r3
        mov DMDY, r3
        mov r2, #HORIZON        ; rows HORIZON - o .. HORIZON + o
        sub r2, r8
        mov DMX2, r2
        add r2, #BG_ROW
        mov DMX1, r2
        mov r3, r8
        sll r3
        dec r3
        mov DMDX, r3
        mov DMPL, #PEN_LIGHT
        mov r3, back_page
        sll r3
        mov DMVP, r3
        mov r7, #DMC_OPAQUE
        call dma_go
        pop r6
        pop r1
        pop r0
        ret

; Mark both pages' columns r2 to r3 - 1 not known (a slot's sprite moved or changed: each
; page must redraw them, whichever drew it last). Uses r0-r2, rr4.
unknown2:
        pushw rr12
        push r2
        movw rr12, #drawn0
        call unknown
        pop r2
        movw rr12, #drawn1
        call unknown
        popw rr12
        ret

; Mark the page's (rr12) columns r2 to r3 - 1 (r2 < r3) not known. Uses r0, r1, rr4.
unknown:
        clr r4
        mov r5, r2
        addw rr4, rr12
        addw rr4, #RAYS
        mov r1, r3
        sub r1, r2
        mov r0, #$FF
.mark:  mov (rr4)+, r0
        dbnz r1, .mark
        ret

; The sprites over this frame's redrawn columns, far to near: in each, where the sprite is
; nearer than the wall (taller), its strip (half-height h, texel column u = (8j + 4) / h at
; place j across it) see-through over the rows it covers. What doesn't change across a
; sprite is worked out once (sp_bank ...), and u carried from column to column: 8 more, a
; remainder r6 over h. Changes r10-r15.
sprites:
        movw rr14, #0           ; r15: the place in sorder
.each:  cmp r15, #VIEW_SLOTS
        br nz, .one
        ret
.one:   mov r0, sorder(rr14)    ; the slot: r0 = k
        clr r2                  ; rr2 = 4k: its sproj
        mov r3, r0
        sll r3
        sll r3
        mov r1, sproj(rr2)
        cmp r1, #0
        jmp z, .next            ; not in view
        mov r8, r1              ; r8 = h
        mov r1, sproj + 1(rr2)
        mov r11, r1             ; rr10 = the ray, from the first
        clr r10
        mov r1, sproj + 2(rr2)
        mov r9, r1              ; r9 = the ray after the last
        mov r1, sproj + 3(rr2)
        mov r12, r1             ; r12 = j, the place across the sprite
        mov r3, r0              ; its art
        clr r2
        mov r5, sart(rr2)
        clr r4                  ; its strips: the art's first image bank, and h's
        mov r0, spr_base - 1(rr4)
        clr r2
        mov r3, r8
        mov r1, strip_bank(rr2)
        add r0, r1
        mov sp_bank, r0
        mov r0, strip_line(rr2)
        mov sp_line, r0
        mov r0, strip_row(rr2)
        mov sp_row, r0
        mov r3, r8              ; rows HORIZON - h .. HORIZON + h, in the view
        cmp r3, #MAX_HALF + 1
        br c, .rows
        mov r3, #MAX_HALF
.rows:  mov r2, #HORIZON
        sub r2, r3
        mov sp_top, r2
        sll r3
        mov sp_n, r3
        clr r4                  ; u = (8j + 4) / h: r12 = 2u, r6 the remainder
        mov r5, r12
        mult rr4, #SPR_W
        addw rr4, #SPR_W / 2
        clr r6
        mov r7, r8
        div rr4, rr6
        sll r5
        mov r12, r5
.col:   mov r0, fresh(rr10)     ; redrawn this frame?
        mov r1, dframe
        cmp r0, r1
        br nz, .skip
        mov r0, heights(rr10)   ; and the wall further (shorter)?
        and r0, #$7F
        cmp r0, r8
        br nc, .skip
        mov r7, sp_bank         ; its strip: lines + 2u
        mov DMBR, r7
        mov r7, sp_line
        or r7, r12
        mov DMY1, r7
        mov r7, r11
        sll r7
        mov DMY2, r7            ; to screen columns 2i, 2i+1
        mov r4, sp_row
        mov r2, sp_top
        mov r3, sp_n
        mov r7, #DMC_CLEAR      ; pen 0 is see-through
        call copy
.skip:  add r6, #SPR_W          ; the next column's u
.u:     cmp r6, r8
        br c, .un
        sub r6, r8
        add r12, #2
        br .u
.un:    inc r11
        cmp r11, r9
        br nz, .col
.next:  inc r15
        jmp .each

; The gun over this frame's redrawn columns among its own (GUN_RAY, GUN_RAYS of them), its
; frame `gun_pg` holds for the page, see-through and through PEN_GUN: one copy for each run
; of redrawn columns. Uses r0-r7, r10, r11.
gun_draw:
        clr r4
        mov r5, back_page
        mov r7, gun_pg(rr4)     ; r6 = the frame's first line, GUN_LINE + GUN_W * frame
        mult rr6, #GUN_W        ;   (r6 zero, r7 the product's low byte)
        add r7, #GUN_LINE
        mov r6, r7
        mov r1, dframe
        clr r10
        mov r11, #GUN_RAY       ; rr10 = the ray
.scan:  cmp r11, #GUN_RAY + GUN_RAYS
        br nz, .look
        ret
.look:  mov r0, fresh(rr10)
        cmp r0, r1
        br z, .run
        inc r11
        br .scan
.run:   mov r2, r11             ; r2 = the run's first ray
.more:  inc r11
        cmp r11, #GUN_RAY + GUN_RAYS
        br z, .copy
        mov r0, fresh(rr10)
        cmp r0, r1
        br z, .more
.copy:  mov DMBR, #BG_IMAGE
        mov r7, r2              ; from line GUN_LINE + GUN_W * frame + 2 (first - GUN_RAY)
        sub r7, #GUN_RAY
        sll r7
        add r7, r6
        mov DMY1, r7
        mov r7, r2              ; to screen columns 2 first ..
        sll r7
        mov DMY2, r7
        mov r7, r11             ; .. 2 (after - first) of them
        sub r7, r2
        sll r7
        dec r7
        mov DMDY, r7
        mov DMX1, #0
        mov DMX2, #GUN_ROW
        mov DMDX, #GUN_H - 1
        mov DMPL, #PEN_GUN
        mov r7, back_page
        sll r7
        mov DMVP, r7
        mov r7, #DMC_CLEAR
        call dma_go
        br .scan

; Copy r3 rows (1-VIEW_H) to screen row r2 of the back page's columns at DMY2, from row r4
; of the strip DMBR and DMY1 name, with DMC r7, pens as they are. Uses r3, r7.
copy:   mov DMPL, #PEN_LIGHT
        mov DMX2, r2            ; to screen rows r2 ..
        mov DMX1, r4            ; ... from the strip's rows r4 ..
        dec r3
        mov DMDX, r3            ; height - 1
        mov DMDY, #RAY_W - 1    ; width - 1, in lines (screen columns)
        mov r3, back_page       ; DMVP bit 1: write VRAM page 1
        sll r3
        mov DMVP, r3
; Start a transfer with DMC = r7 and wait for it. The CPU halts until the DMA's request,
; with every other interrupt masked meanwhile (Timer1's request waits, and is taken after;
; so does the UART's, while linked: the longest copy, the whole screen, is shorter than a
; byte on the cable, so none is lost, as `gc-cli --dma-timing` estimates it).
dma_go: di
        push IE0                ; (the UART's interrupt, while linked: src/coop.s)
        mov IE0, #IE0_DMA
        clr IE1
        mov DMC, r7
        halt
        bclr IR0, #7
        mov IE1, #IE1_RUN
        pop IE0
        ei
        ret
