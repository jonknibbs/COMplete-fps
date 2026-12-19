; The ray caster: one ray per RAY_W screen columns, each walked through the map's grid
; (a DDA) to the first wall, its distance made perpendicular to the view (no fisheye) and
; turned into a half-height. tools/model.py is the same maths in Python: change both.
;
; Distances are 8.8 fixed point, in cells. Ray angles are 2048ths of a turn: the player's
; angle times 8, plus the ray's offset (ray_ofs). For a ray at angle ra, in quadrant q
; (ra / 512) at r = ra % 512 into it, |sec ra| and |csc ra| are sec_table[r] and
; sec_table[512 - r], one way round or the other by quadrant: the distance along the ray
; between two crossings of x grid lines (deltaX), and of y grid lines (deltaY).
;
; Speed: memory moves to absolute addresses cost 15 cycles and indexed ones 11, so the ray
; index stays in r15 (rr14, with r14 0) and the tables are read by it.

; (delta * r1) >> 8, as delta's high byte times r1 plus the high byte of its low byte times
; r1: into word register wd (dh, dl) from sh, sl. r1 is 0-255. Uses rr2.
        .macro frac wd, dh, dl, sh, sl
        clr r2
        mov r3, \sl
        mult rr2, r1
        clr \dh
        mov \dl, \sh
        mult \wd, r1
        add \dl, r2
        adc \dh, #0
        .endm

; The distance to a ray's first crossing when it steps up (+x or +y): delta * (256 - f)
; / 256, with r1 = 256 - f, which is 0 when f is 0: then the whole delta (sw).
        .macro side_pos wd, dh, dl, sh, sl, sw
        cmp r1, #0
        br nz, .m\@
        movw \wd, \sw
        br .d\@
.m\@:   frac \wd, \dh, \dl, \sh, \sl
.d\@:
        .endm

; The walk: rr4 = sideX, rr6 = sideY (the distance to the next x and y crossings), rr10 =
; deltaX, rr12 = deltaY, rr8 = the cell (y * 16 + x; r8 = 0), r0 = 0. Step whichever
; crossing is nearer, moving the cell by sx or sy, until the cell is a wall. The map's
; border is wall, so every ray stops inside the map.
        .macro dda sx, sy
        clr r0
.l\@:   cmpw rr4, rr6
        br nc, .y\@             ; sideX >= sideY: cross a y line
        addw rr4, rr10
        add r9, #\sx
        cmp r0, GAME_MAP(rr8)
        br z, .l\@
        jmp hit_x
.y\@:   addw rr6, rr12
        add r9, #\sy
        cmp r0, GAME_MAP(rr8)
        br z, .l\@
        jmp hit_y
        .endm

; Cast every ray into `heights`, unless the player hasn't moved or turned since the last
; cast. Changes every register.
cast:   movw rr0, px            ; the pose, against the last cast's
        movw rr2, cast_x
        cmpw rr0, rr2
        br nz, .moved
        movw rr0, py
        movw rr2, cast_y
        cmpw rr0, rr2
        br nz, .moved
        mov r0, pa
        mov r1, cast_a
        cmp r0, r1
        br nz, .moved
        ret
.moved: movw rr0, px
        movw cast_x, rr0
        movw rr0, py
        movw cast_y, rr0
        mov r3, pa
        mov cast_a, r3
        clr r2
        mult rr2, #8
        movw pa8, rr2
        mov r0, px + 1          ; the fractions, and 256 minus them
        mov fx, r0
        neg r0
        mov fxn, r0
        mov r0, py + 1
        mov fy, r0
        neg r0
        mov fyn, r0
        mov r0, py              ; the player's cell
        swap r0
        mov r1, px
        or r0, r1
        mov pidx, r0
        movw rr14, #0           ; the ray
cast_ray:
        mov r3, ray_ofs_lo(rr14) ; ra = pa8 + ray_ofs
        mov r2, ray_ofs_hi(rr14)
        movw rr0, pa8
        addw rr2, rr0
        sll r3                  ; rr2 = 2 * ra
        rlc r2
        mov r1, r2              ; r1 = q * 2: ra's bits 9-10
        srl r1
        and r1, #6
        and r2, #3              ; rr2 = 2r, rr6 = 2 (512 - r): offsets into sec_table
        movw rr6, #1024
        subw rr6, rr2
        clr r8                  ; rr8 = the player's cell
        mov r0, pidx
        mov r9, r0
        jmp @quadrants(r1)

quadrants:
        .dw quad0, quad1, quad2, quad3

; 0-90 degrees: +x, +y. deltaX = sec r, deltaY = csc r.
quad0:  movw rr10, sec_table(rr2)
        movw rr12, sec_table(rr6)
        mov r1, fxn
        side_pos rr4, r4, r5, r10, r11, rr10
        mov r1, fyn
        side_pos rr6, r6, r7, r12, r13, rr12
        dda 1, 16

; 90-180: -x, +y. deltaX = csc r, deltaY = sec r.
quad1:  movw rr10, sec_table(rr6)
        movw rr12, sec_table(rr2)
        mov r1, fx
        frac rr4, r4, r5, r10, r11
        mov r1, fyn
        side_pos rr6, r6, r7, r12, r13, rr12
        dda $FF, 16

; 180-270: -x, -y. deltaX = sec r, deltaY = csc r.
quad2:  movw rr10, sec_table(rr2)
        movw rr12, sec_table(rr6)
        mov r1, fx
        frac rr4, r4, r5, r10, r11
        mov r1, fy
        frac rr6, r6, r7, r12, r13
        dda $FF, $F0

; 270-360: +x, -y. deltaX = csc r, deltaY = sec r.
quad3:  movw rr10, sec_table(rr6)
        movw rr12, sec_table(rr2)
        mov r1, fxn
        side_pos rr4, r4, r5, r10, r11, rr10
        mov r1, fy
        frac rr6, r6, r7, r12, r13
        dda 1, $F0

; The ray hit an x side (a north-south face, light) at sideX - deltaX, or a y side (an
; east-west face, dark) at sideY - deltaY: the distance along the ray into rr4 and the
; shade into r8. Make the distance perpendicular to the view (d - d * k / 256, k from
; ray_k): the fisheye fix. (Fixing the half-height instead, with one multiply, saves 4% of
; a frame but rounds flat walls into steps.)
hit_x:  subw rr4, rr10
        clr r8
        br perp
hit_y:  subw rr6, rr12
        movw rr4, rr6
        mov r8, #$80
perp:   mov r1, ray_k(rr14)
        cmp r1, #0
        br z, hh_lookup
        frac rr6, r6, r7, r4, r5
        subw rr4, rr6

; The half-height for distance rr4 (8.8) into r0, from three tables by range: under 1
; cell the wall fills the column; [1, 4) cells by 1/64ths (hh_near), [4, 16) by 1/16ths
; (hh_far), [16, 64) by 1/4ths (hh_far2); beyond, 1.
hh_lookup:
        cmp r4, #0
        br nz, .near
        mov r0, #MAX_HALF
        br store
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
        br store
.far:   cmp r4, #16
        br nc, .far2
        swap r4                 ; (hi << 4) | (lo >> 4), 64-255
        swap r5
        and r5, #$0F
        or r5, r4
        clr r4
        mov r0, hh_far - 64(rr4)
        br store
.far2:  cmp r4, #64
        br nc, .beyond
        sll r4                  ; (hi << 2) | (lo >> 6), 64-255
        sll r4
        rl r5
        rl r5
        and r5, #3
        or r5, r4
        clr r4
        mov r0, hh_far2 - 64(rr4)
        br store
.beyond:
        mov r0, #1

; Store the half-height r0 and shade r8 as this ray's `heights` byte; on to the next ray.
store:  or r0, r8
        mov heights(rr14), r0
        inc r15
        cmp r15, #RAYS
        jmp nz, cast_ray
        ret
