; The view: one tick of logic (`update`: turning and walking) and one frame of drawing
; (`render`: cast the rays, then draw the columns that changed).

; ----------------------------------------------------------------- one tick of logic
; Left and Right turn TURN a tick; Up walks WALK forward, Down as far back.
update: call read_input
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
        bbc r0, #PAD_DOWN, .done
        mov r1, pa
        add r1, #128            ; backwards
        call walk
.done:  ret

; Move the player one step towards angle r1: x by move_cos[r1], y by move_cos[r1 - 64].
; Each axis moves on its own, unless the point RADIUS ahead of the player on that axis is
; in a wall: so the player slides along a wall rather than stopping, and never comes
; within RADIUS of one head on.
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
        movw py, rr0
.done:  ret

; The map cell at column r2, row r3 (0-15) into r2, with Z set if it is empty. Uses rr8.
cell:   mov r9, r3
        swap r9
        or r9, r2
        clr r8
        mov r2, GAME_MAP(rr8)
        cmp r2, #0
        ret

; ----------------------------------------------------------------- one frame
render: pushw rr10
        pushw rr12
        pushw rr14
        call cast
        call draw
        popw rr14
        popw rr12
        popw rr10
        ret

; Draw the back page's columns whose `heights` or `texcols` byte differs from what that
; page holds (`drawn0` or `drawn1`, the page's last frame, two frames ago). The DMA copies
; the ray's strip (2 columns: a wall of its half-height and type, its texel column, its
; side's shade) over the rows either wall covers: a textured wall changes all through when
; it moves, but the ceiling and floor beyond both walls never change. Changes r10-r13.
draw:   movw rr12, #drawn0
        mov r0, back_page
        cmp r0, #0
        br z, .page
        movw rr12, #drawn1
.page:  movw rr10, #0           ; rr10 = the ray
.col:   mov r0, heights(rr10)   ; r0, r1: what to draw; r2, r3: what the page holds
        mov r1, texcols(rr10)
        mov r2, @rr12
        mov r3, RAYS(rr12)
        cmp r0, r2
        br nz, .new
        cmp r1, r3
        jmp z, .next
.new:   mov @rr12, r0
        mov RAYS(rr12), r1
        mov r5, r1              ; the strip's image bank: TEX_IMAGE + set * SET_BANKS + h / 16,
        srl r5                  ;   set = (type - 1) * 2 + side
        srl r5
        and r5, #$1E
        bbc r0, #7, .light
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
.rows:  mov r2, #HORIZON        ; rows 80 - larger .. 80 + larger
        sub r2, r6
        mov r3, r6
        sll r3
        call band
        br .next
.whole: clr r2                  ; not known: the whole column
        mov r3, #SCREEN_H
        call band
.next:  incw rr12
        inc r11
        cmp r11, #RAYS
        jmp nz, .col
        ret

; Copy r3 rows (1-160) from row r2 of the strip DMBR and DMY1 name to the same rows of the
; back page's columns at DMY2. Uses r3, r7.
band:   mov DMX1, r2            ; the strip's rows (screen y) ...
        mov DMX2, r2            ; ... to the same rows
        dec r3
        mov DMDX, r3            ; height - 1
        mov DMDY, #RAY_W - 1    ; width - 1, in lines (screen columns)
        mov DMPL, #PEN_LIGHT    ; the strips hold the shades: pens as they are
        mov r3, back_page       ; DMVP bit 1: write VRAM page 1
        sll r3
        mov DMVP, r3
        mov r7, #DMC_OPAQUE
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
