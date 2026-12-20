; Sprites: monsters and things standing in a cell (a barrel, a lamp, a pickup) drawn as
; flat pictures that always face the player, a cell wide and tall like a wall. `project`
; places each across the view once a pose (after the rays), keeping the VIEW_SLOTS nearest
; seen in the view's slots; `draw` in src/view.s copies their columns over the walls, far
; to near, where the wall behind is further than the sprite. tools/model.py is the same
; maths in Python: change both.
;
; A sprite at offset (dx, dy) from the player (8.8 cells) is at depth = dx cos a + dy sin a
; along the view and lateral = -dx sin a + dy cos a across it (to the right). Its
; half-height comes from depth as a wall's does, and its centre is lateral * scale(depth)
; rays from the view's centre, scale being D / depth (rays a cell spans there). It is
; h rays wide (a cell is as wide as it is tall: h rays are 2h pixels).

; The signs of depth's and lateral's terms by the view's quadrant (pa / 64): bit 0 for x's
; term, bit 1 for y's. depth: + cos, + sin; lateral: - sin, + cos.
dsigns: .db 0, 1, 3, 2
lsigns: .db 1, 3, 2, 0

; Signed (|rr4| * r1) >> 8 into rr6: negative when r0's bit 0 is set. Uses rr2.
term:   frac rr6, r6, r7, r4, r5
        bbc r0, #0, .pos
        com r6
        com r7
        incw rr6
.pos:   ret

; sdx * \xm + sdy * \ym (each >> 8) into rr6, with the terms' signs in r8 (bit 0 x's, bit 1
; y's). \xm, \ym: cmag or smag. Uses r0-r7.
        .macro terms xm, ym
        movw rr4, sdx
        mov r1, \xm
        mov r0, r8
        call term
        movw acc, rr6
        movw rr4, sdy
        mov r1, \ym
        mov r0, r8
        srl r0
        call term
        movw rr0, acc
        addw rr6, rr0
        .endm

; Place the monsters (spx, spy: src/monsters.s; in co-op the other player after them) and
; the map's things not taken (MAP_THINGS, `taken`) for the pose, in that order: each one
; seen goes into a free view slot (sproj, sart, sdepth) or, all full, in place of the
; farthest (the first of equal ones) if it is nearer; a monster's slot is its mslot. Then
; sorder, the slots far to near. Called by cast when the pose has changed or a monster
; moved. Changes every register.
project:
        mov r3, pa              ; rr2 = 2r, rr6 = 2 (512 - r): r = (pa * 8) % 512
        clr r2
        mult rr2, #8
        and r2, #1
        sll r3
        rlc r2
        movw rr6, #1024
        subw rr6, rr2
        mov r0, sin_table + 1(rr2)  ; |sin r|
        mov r1, sin_table + 1(rr6)  ; |cos r|
        mov r4, pa
        bbc r4, #6, .even       ; quadrants 1 and 3: sin and cos change places
        mov r5, r0
        mov r0, r1
        mov r1, r5
.even:  mov smag, r0
        mov cmag, r1
        swap r4                 ; the quadrant: pa >> 6
        srl r4
        srl r4
        and r4, #3
        mov r5, r4
        clr r4
        mov r0, dsigns(rr4)
        mov dsg, r0
        mov r0, lsigns(rr4)
        mov lsg, r0
        clr r0
        mov spr_moved, r0
        mov vfill, r0           ; the slots empty
        movw rr0, #sproj
        clr r2
.empty: mov (rr0)+, r2          ; sproj, sart, sorder
        cmpw rr0, #sorder + VIEW_SLOTS
        br nz, .empty
        movw rr0, #sdepth
.empty2:
        mov (rr0)+, r2
        cmpw rr0, #sdepth + 2 * VIEW_SLOTS
        br nz, .empty2
        movw rr0, #mslot
        mov r2, #$FF
.empty3:
        mov (rr0)+, r2
        cmpw rr0, #mslot + MON_SLOTS
        br nz, .empty3
        clr r15                 ; r15 = k: the monsters
.mon:   mov r0, nmon
        cmp r15, r0
        br z, .things
        mov r0, r15
        mov cmon, r0
        clr r12                 ; rr12 = k, then 2k
        mov r13, r15
        mov r0, stype(rr12)
        mov cart, r0
        sll r13
        movw rr4, spx(rr12)
        movw rr6, spy(rr12)
        call place
        inc r15
        br .mon
.things:
        clr r15                 ; r15 = k: the things
.thing: mov r0, GAME_MAP + MAP_THINGS
        cmp r15, r0
        jmp z, sort
        mov r9, r15             ; taken: not seen
        call bit_of
        mov r0, taken(rr2)
        and r0, r1
        br nz, .tnext
        clr r12                 ; rr12 = 3k: its entry
        mov r13, r15
        add r13, r15
        add r13, r15
        mov r0, GAME_MAP + MAP_THINGS + 3(rr12)
        mov cart, r0
        mov r0, #$FF
        mov cmon, r0
        mov r4, GAME_MAP + MAP_THINGS + 1(rr12)
        mov r5, #$80
        mov r6, GAME_MAP + MAP_THINGS + 2(rr12)
        mov r7, #$80
        call place
.tnext: inc r15
        jmp .thing

; One sprite standing at (rr4, rr6), 8.8, with art `cart` (and monster `cmon`, $FF: a
; thing): placed for the pose, and kept in a view slot if seen (`keep`). Keeps r15.
place:  movw rr0, px            ; dx = its x - px
        subw rr4, rr0
        movw rr0, py            ; dy
        subw rr6, rr0
        clr r0                  ; their sizes and signs
        bbc r4, #7, .xpos
        com r4
        com r5
        incw rr4
        or r0, #1
.xpos:  bbc r6, #7, .ypos
        com r6
        com r7
        incw rr6
        or r0, #2
.ypos:  mov sgn, r0
        movw sdx, rr4
        movw sdy, rr6
        mov r1, dsg             ; depth = dx cos + dy sin
        xor r0, r1
        mov r8, r0
        cmp r0, #3              ; both terms negative: behind, no need to multiply
        br nz, .depth
        ret
.depth: terms cmag, smag
        bbc r6, #7, .ahead
        ret                     ; behind
.ahead:
        cmpw rr6, #MIN_DEPTH    ; too near
        jmp c, .unseen
        cmpw rr6, #$4000        ; too far
        jmp nc, .unseen
        movw cdepth, rr6
        mov r0, vfill           ; the slots full: only one nearer than the farthest gets in,
        cmp r0, #VIEW_SLOTS     ;   so no need to place one that isn't (as `.full` would
        br c, .lat              ;   leave it)
        movw rr0, far_d
        cmpw rr6, rr0
        jmp nc, .unseen
.lat:   mov r0, sgn             ; lateral = -dx sin + dy cos
        mov r1, lsg
        xor r0, r1
        mov r8, r0
        terms smag, cmag
        clr r0                  ; |lateral| and its sign
        bbc r6, #7, .lpos
        com r6
        com r7
        incw rr6
        mov r0, #$80
.lpos:  mov lneg, r0
        movw latm, rr6
        movw rr4, cdepth
        call lookup             ; r0 = the half-height, rr6 = the scale (8.8)
        mov shh, r0
        movw rr4, latm          ; |lateral| * scale >> 8 (8.8 rays): r4 Lh, r5 Ll, r6 Sh, r7 Sl
        clr r0
        mov r1, r4
        mult rr0, r6            ; Lh * Sh, the high byte
        cmp r0, #0
        jmp nz, .unseen
        cmp r1, #$74            ; 116 rays out or more: off the view, however wide
        jmp nc, .unseen
        mov r0, r1
        clr r1
        clr r2
        mov r3, r4
        mult rr2, r7            ; + Lh * Sl
        addw rr0, rr2
        jmp c, .unseen
        clr r2
        mov r3, r5
        mult rr2, r6            ; + Ll * Sh
        addw rr0, rr2
        jmp c, .unseen
        clr r2
        mov r3, r5
        mult rr2, r7            ; + (Ll * Sl) >> 8
        mov r3, r2
        clr r2
        addw rr0, rr2
        jmp c, .unseen
        cmpw rr0, #$7400
        jmp nc, .unseen
        addw rr0, #$80          ; rounded to rays: xr
        mov r1, r0
        clr r0
        mov r2, lneg
        bbc r2, #7, .right
        com r0
        com r1
        incw rr0
.right: addw rr0, #RAYS / 2     ; left = 50 + xr - h / 2 (signed)
        clr r2
        mov r3, shh
        srl r3
        subw rr0, rr2
        clr r2                  ; rr2 = left + h, the ray after its last
        mov r3, shh
        addw rr2, rr0
        bbs r2, #7, .unseen     ; all left of the view
        cmpw rr2, #RAYS
        br c, .x1
        movw rr2, #RAYS
.x1:    movw rr4, rr0           ; rr4 = the first ray in the view
        bbc r4, #7, .x0
        movw rr4, #0
.x0:    cmpw rr4, rr2
        jmp nc, .unseen         ; all right of the view
        movw rr6, rr4           ; r7 = its place in the sprite: first - left
        subw rr6, rr0
; Seen: half-height shh, first ray r5, the ray after its last r3, place r7, depth cdepth.
; Into the next free slot, or (nearer than the farthest: checked above) in its place.
        mov r0, vfill
        cmp r0, #VIEW_SLOTS
        br nc, .full
        mov r2, r0              ; r2 = the slot
        inc r0
        mov vfill, r0
        br .put
.unseen:
        ret
.full:  mov r2, far_s           ; the farthest's slot
        mov r0, nmon            ; its monster, if one, leaves the view (those placed: nmon,
        mov r9, r0              ;   with the other player in co-op; the rest have none)
        clr r8
.who:   cmp r8, r9
        br z, .put
        clr r0
        mov r1, r8
        movw rr10, rr0
        mov r0, mslot(rr10)
        cmp r0, r2
        br nz, .whon
        mov r0, #$FF
        mov mslot(rr10), r0
.whon:  inc r8
        br .who
.put:   clr r0                  ; r2 = the slot: its sproj, sart, sdepth
        mov r1, r2
        movw rr10, rr0          ; rr10 = the slot
        sll r1
        movw rr8, rr0           ; rr8 = 2 * it
        sll r1
        movw rr12, rr0          ; rr12 = 4 * it
        mov r0, shh
        mov sproj(rr12), r0
        mov sproj + 1(rr12), r5
        mov sproj + 2(rr12), r3
        mov sproj + 3(rr12), r7
        mov r0, cart
        mov sart(rr10), r0
        movw rr0, cdepth
        movw sdepth(rr8), rr0
        mov r0, cmon            ; a monster's slot
        cmp r0, #$FF
        br z, .all
        clr r8
        mov r9, r0
        mov mslot(rr8), r2
.all:   mov r0, vfill           ; all filled: which is the farthest now
        cmp r0, #VIEW_SLOTS
        br z, farthest
        ret

; Slot \j against the farthest so far (r2, its depth rr8): further, it is.
        .macro far_one j
        movw rr10, sdepth + 2 * \j
        cmpw rr10, rr8
        br c, .f\@              ; nearer
        br z, .f\@              ; as far: the first stays
        mov r2, #\j
        movw rr8, rr10
.f\@:
        .endm

; The farthest of the full slots (the first of equal depths): far_s, its depth far_d
; (unrolled: it runs each time a slot's taken over). Uses r0-r2, rr8-rr10.
farthest:
        clr r2
        movw rr8, sdepth
        far_one 1
        far_one 2
        far_one 3
        far_one 4
        far_one 5
        far_one 6
        far_one 7
        .if VIEW_SLOTS != 8
        .error "farthest: one far_one a slot"
        .endif
        mov far_s, r2
        movw rr0, rr8
        movw far_d, rr0
        ret

; sorder: the slots by sdepth, far to near (an insertion sort: equal depths keep the
; slots' order; an empty slot is depth 0).
sort:   clr r15                 ; k
.k:     cmp r15, #VIEW_SLOTS
        br z, .done
        clr r8                  ; rr6 = sdepth[k]
        mov r9, r15
        sll r9
        movw rr6, sdepth(rr8)
        clr r10                 ; rr10 = j: k's place
        mov r11, r15
.j:     cmp r11, #0
        br z, .put
        mov r0, sorder - 1(rr10)
        clr r8                  ; rr4 = sdepth[sorder[j - 1]]
        mov r9, r0
        sll r9
        movw rr4, sdepth(rr8)
        cmpw rr4, rr6
        br nc, .put             ; as far or further: k goes after it
        mov sorder(rr10), r0
        dec r11
        br .j
.put:   mov r0, r15
        mov sorder(rr10), r0
        inc r15
        br .k
.done:  ret

; The half-height (r0) and scale (rr6, 8.8 rays a cell) for depth rr4 (under $4000), from
; the tables by range as hh_lookup in src/cast.s. Uses rr4.
lookup: cmp r4, #0
        br nz, .near
        mov r0, hh_close(rr4)
        sll r5
        rlc r4
        movw rr6, sc_close(rr4)
        ret
.near:  cmp r4, #4
        br nc, .far
        dec r4                  ; ((hi - 1) << 6) | (lo >> 2)
        rr r4
        rr r4
        srl r5
        srl r5
        or r5, r4
        clr r4
        mov r0, hh_near(rr4)
        sll r5
        rlc r4
        movw rr6, sc_near(rr4)
        ret
.far:   cmp r4, #16
        br nc, .far2
        swap r4                 ; (hi << 4) | (lo >> 4), 64-255
        swap r5
        and r5, #$0F
        or r5, r4
        clr r4
        mov r0, hh_far - 64(rr4)
        sll r5
        rlc r4
        movw rr6, sc_far - 128(rr4)
        ret
.far2:  sll r4                  ; (hi << 2) | (lo >> 6), 64-255
        sll r4
        rl r5
        rl r5
        and r5, #3
        or r5, r4
        clr r4
        mov r0, hh_far2 - 64(rr4)
        sll r5
        rlc r4
        movw rr6, sc_far2 - 128(rr4)
        ret
