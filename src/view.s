; The view: one tick of logic (`update`: turning and walking) and one frame of drawing
; (`render`: cast the rays, then draw the columns that changed).

; ----------------------------------------------------------------- one tick of logic
; Left and Right turn TURN a tick; Up walks WALK forward, Down as far back; the player takes
; the pickups they reach (src/pickups.s); B shoots and the monsters move (src/monsters.s);
; A opens a door (src/doors.s), and the doors move; then the
; sound (src/sound.s). Health run out, the level starts again. C shows or hides the frame
; rate.
update: call read_input
        mov r0, pad_new
        bbc r0, #PAD_C, .pose
        mov r0, fps_on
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
        bbc r0, #PAD_DOWN, .doors
        mov r1, pa
        add r1, #128            ; backwards
        call walk
.doors: call pickups
        call monsters
        call doors
        call footsteps
        mov r0, hp
        cmp r0, #0
        br nz, .sound
        call restart
.sound: jmp sound_tick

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
render: pushw rr10
        pushw rr12
        pushw rr14
        call hud_state
        call cast
        call draw
        call hud
        popw rr14
        popw rr12
        popw rr10
        ret

; Draw the back page's columns whose `heights` or `texcols` byte differs from what that
; page holds (`drawn0` or `drawn1`, the page's last frame, two frames ago). The DMA copies
; the ray's strip (2 columns: a wall of its half-height and type, its texel column, its
; side's shade) over the rows either wall covers: a textured wall changes all through when
; it moves, but the ceiling and floor beyond both walls never change.
;
; Then the sprites, far to near, over the columns redrawn this frame: a sprite that moved
; on the view (its `sproj` record differs from the page's) first marks its old and new
; columns not known, so they are redrawn whole. Changes r10-r15.
draw:   movw rr12, #drawn0
        mov r0, back_page
        cmp r0, #0
        br z, .page
        movw rr12, #drawn1
.page:  mov r0, dframe          ; this frame's mark for `fresh`
        inc r0
        mov dframe, r0
        clr r10                 ; r10 = the sprite, rr14 = 4 * it
        movw rr14, #0
.spr:   mov r0, nspr
        cmp r10, r0
        jmp z, .walls
        movw rr8, rr12          ; rr8 = the page's record of it
        addw rr8, rr14
        mov r0, sproj(rr14)
        mov r1, 2 * RAYS(rr8)
        cmp r0, r1
        br nz, .moved
        mov r0, sproj + 1(rr14)
        mov r1, 2 * RAYS + 1(rr8)
        cmp r0, r1
        br nz, .moved
        mov r0, sproj + 2(rr14)
        mov r1, 2 * RAYS + 2(rr8)
        cmp r0, r1
        br nz, .moved
        mov r0, sproj + 3(rr14)
        mov r1, 2 * RAYS + 3(rr8)
        cmp r0, r1
        br z, .same
.moved: mov r0, 2 * RAYS(rr8)   ; where it was
        cmp r0, #0
        br z, .now
        mov r2, 2 * RAYS + 1(rr8)
        mov r3, 2 * RAYS + 2(rr8)
        call unknown
.now:   mov r0, sproj(rr14)     ; where it is
        mov 2 * RAYS(rr8), r0
        cmp r0, #0
        br z, .rest
        mov r2, sproj + 1(rr14)
        mov r3, sproj + 2(rr14)
        call unknown
.rest:  mov r0, sproj + 1(rr14)
        mov 2 * RAYS + 1(rr8), r0
        mov r0, sproj + 2(rr14)
        mov 2 * RAYS + 2(rr8), r0
        mov r0, sproj + 3(rr14)
        mov 2 * RAYS + 3(rr8), r0
.same:  inc r10
        add r15, #4
        jmp .spr
.walls: movw rr10, #0           ; rr10 = the ray
.col:   mov r0, heights(rr10)   ; r0, r1: what to draw; r2, r3: what the page holds
        mov r1, texcols(rr10)
        mov r2, @rr12
        mov r3, RAYS(rr12)
        cmp r0, r2
        br nz, .new
        cmp r1, r3
        jmp z, .next
.new:   mov r4, dframe          ; redrawn: sprites go over it
        mov fresh(rr10), r4
        mov @rr12, r0
        mov RAYS(rr12), r1
        mov r5, r1              ; the strip's image bank: TEX_IMAGE + set * SET_BANKS + h / 16,
        srl r5                  ;   set = (type - 1) * 2 + side
        srl r5
        and r5, #$1E
        bbc r0, #7, .light
        cmp r5, #2 * (DOOR_TYPE - 1)
        jmp z, .door            ; the door's dark side: a way of its own
        inc r5
.light: clr r4
        mult rr4, #SET_BANKS    ; r5 = set * SET_BANKS
        mov r6, r0
        and r6, #$7F            ; r6 = the half-height
        mov r7, r6
        swap r7
        and r7, #$07
        add r5, r7
        add r5, #TEX_IMAGE
        mov DMBR, r5
        mov r7, r6              ; its lines: (h % 16) * 16 + 2u
        swap r7
        and r7, #$F0
        mov r5, r1
        and r5, #$07
        sll r5
        or r7, r5
        mov DMY1, r7
        mov r7, r11
        sll r7
        mov DMY2, r7            ; to screen columns 2i, 2i+1
        cmp r3, #$FF
        br z, .whole
        and r2, #$7F            ; the larger half-height, at most the screen's
        cmp r2, r6
        br c, .max
        mov r6, r2
.max:   cmp r6, #MAX_HALF + 1
        br c, .rows
        mov r6, #MAX_HALF
.rows:  mov r2, #HORIZON        ; rows HORIZON - larger .. HORIZON + larger
        sub r2, r6
        mov r3, r6
        sll r3
        call band
        br .next
.whole: clr r2                  ; not known: the whole column
        mov r3, #VIEW_H
        call band
.next:  incw rr12
        inc r11
        cmp r11, #RAYS
        jmp nz, .col
        jmp sprites

; The door's dark side has no strips of its own: its light side's (set r5), darkened as it
; copies, as .light .. .next do the rest. The door is seldom in view, so this costs little.
.door:  clr r4
        mult rr4, #SET_BANKS
        mov r6, r0
        and r6, #$7F            ; r6 = the half-height
        mov r7, r6
        swap r7
        and r7, #$07
        add r5, r7
        add r5, #TEX_IMAGE
        mov DMBR, r5
        mov r7, r6              ; its lines: (h % 16) * 16 + 2u
        swap r7
        and r7, #$F0
        mov r5, r1
        and r5, #$07
        sll r5
        or r7, r5
        mov DMY1, r7
        mov r7, r11
        sll r7
        mov DMY2, r7
        cmp r3, #$FF
        br nz, .dknown
        mov r6, #MAX_HALF       ; not known: the whole column (HORIZON - MAX_HALF is row 0)
        br .drows
.dknown:
        and r2, #$7F            ; the larger half-height, at most the screen's
        cmp r2, r6
        br c, .dmax
        mov r6, r2
.dmax:  cmp r6, #MAX_HALF + 1
        br c, .drows
        mov r6, #MAX_HALF
.drows: and r0, #$7F            ; r0 = the door's half-height in the view
        cmp r0, #MAX_HALF + 1
        br c, .dk
        mov r0, #MAX_HALF
.dk:    mov r1, r6              ; r1 = the band's floor rows under the door
        sub r1, r0
        mov r2, #HORIZON        ; the ceiling's rows and the door's, each pen one darker but
        sub r2, r6              ;   pen 0 (the ceiling's, which no texture uses)
        mov r3, r6
        add r3, r0
        mov r7, #DMC_OPAQUE
        mov r6, #PEN_DARK
        call bandp
        cmp r1, #0
        jmp z, .next
        mov r2, #HORIZON        ; then the floor's as they are
        add r2, r0
        mov r3, r1
        call band
        jmp .next

        .if HORIZON != MAX_HALF
        .error "the door's dark side takes the whole column as MAX_HALF about HORIZON"
        .endif
        .if VIEW_H != 2 * HORIZON
        .error "the door's dark side takes the whole column as MAX_HALF about HORIZON"
        .endif

; Mark the page's (rr12) columns r2 to r3 - 1 not known. Uses r0, r2, rr4.
unknown:
        clr r4
        mov r5, r2
        addw rr4, rr12
        mov r0, #$FF
.mark:  mov RAYS(rr4), r0
        incw rr4
        inc r2
        cmp r2, r3
        br nz, .mark
        ret

; The sprites over this frame's redrawn columns, far to near: in each, where the sprite is
; nearer than the wall (taller), its strip (half-height h, texel column u = (8j + 4) / h at
; place j across it) see-through over the rows it covers. Changes r10-r15.
sprites:
        movw rr14, #0           ; r15: the place in sorder
.each:  mov r0, nspr
        cmp r15, r0
        br nz, .one
        ret
.one:   mov r0, sorder(rr14)    ; the sprite: r0 = k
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
        mov r3, r0              ; its type
        clr r2
        mov r5, stype(rr2)
        clr r4                  ; r13 = its strips' image bank: spr_base[type] + h / 16
        mov r1, spr_base - 1(rr4)
        mov r7, r8
        swap r7
        and r7, #$07
        add r1, r7
        mov r13, r1
.col:   mov r0, fresh(rr10)     ; redrawn this frame?
        mov r1, dframe
        cmp r0, r1
        br nz, .skip
        mov r0, heights(rr10)   ; and the wall further (shorter)?
        and r0, #$7F
        cmp r0, r8
        br nc, .skip
        clr r4                  ; u = (8j + 4) / h
        mov r5, r12
        mult rr4, #SPR_W
        addw rr4, #SPR_W / 2
        clr r6
        mov r7, r8
        div rr4, rr6
        sll r5                  ; its lines: (h % 16) * 16 + 2u
        mov r6, r8
        swap r6
        and r6, #$F0
        or r6, r5
        mov DMY1, r6
        mov r5, r13
        mov DMBR, r5
        mov r7, r11
        sll r7
        mov DMY2, r7            ; to screen columns 2i, 2i+1
        mov r3, r8              ; rows HORIZON - h .. HORIZON + h, in the view
        cmp r3, #MAX_HALF + 1
        br c, .rows
        mov r3, #MAX_HALF
.rows:  mov r2, #HORIZON
        sub r2, r3
        sll r3
        mov r7, #DMC_CLEAR      ; pen 0 is see-through
        call bandc
.skip:  inc r12
        inc r11
        cmp r11, r9
        br nz, .col
.next:  inc r15
        jmp .each

; Copy r3 rows (1-VIEW_H) to screen row r2 of the back page's columns at DMY2, from the
; strip DMBR and DMY1 name, ROW_SHIFT rows lower in it (the strips centre walls on row 80,
; the view on HORIZON): every pen (`band`) or as DMC r7 says (`bandc`), pens as they are;
; or with DMC r7 and the pen map r6 (`bandp`). Uses r2, r3, r7.
band:   mov r7, #DMC_OPAQUE
bandc:  mov DMPL, #PEN_LIGHT    ; the strips hold the shades: pens as they are
        br band2
bandp:  mov DMPL, r6
band2:  mov DMX2, r2            ; to screen rows r2 ..
        add r2, #ROW_SHIFT
        mov DMX1, r2            ; ... from the strip's rows r2 + ROW_SHIFT ..
        dec r3
        mov DMDX, r3            ; height - 1
        mov DMDY, #RAY_W - 1    ; width - 1, in lines (screen columns)
        mov r3, back_page       ; DMVP bit 1: write VRAM page 1
        sll r3
        mov DMVP, r3
; Start a transfer with DMC = r7 and wait for it. The CPU halts until the DMA's request,
; with every other interrupt masked meanwhile (Timer1's request waits, and is taken after).
dma_go: di
        mov IE0, #IE0_DMA
        clr IE1
        mov DMC, r7
        halt
        bclr IR0, #7
        mov IE1, #IE1_RUN
        mov IE0, #IE0_RUN
        ei
        ret
