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
; index stays in r15 (rr14, with r14 0) and the tables are read by it. And only the even
; rays (and the last) are always cast: an odd ray whose neighbours hit the same face of the
; same cell (a plain wall's or a door's) hits it too, so its half-height and texel column
; are their mean (`store`), at a quarter of the cost. (A cell can't fit between two rays
; less than one cell apart, and two rays 2 apart are under half a cell apart at the far end
; of a 16x16 map; the two frames beside a door share its cell, so they are always cast.)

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
; crossing is nearer, moving the cell by sx or sy, until the cell is a wall or a door. The
; map's border is wall, so every ray stops inside the map. A ray that passes a door
; carries on from \loop (`resume`).
        .macro dda sx, sy, loop
        clr r0
\loop:  cmpw rr4, rr6
        br nc, .y\@             ; sideX >= sideY: cross a y line
        addw rr4, rr10
        add r9, #\sx
        cmp r0, GAME_MAP(rr8)
        br z, \loop
        jmp hit_x
.y\@:   addw rr6, rr12
        add r9, #\sy
        cmp r0, GAME_MAP(rr8)
        br z, \loop
        jmp hit_y
        .endm

; |sin ra| and |cos ra| (0.8) from sin_table at index registers si and ci, into r8 and r9.
        .macro trig si, ci
        mov r0, sin_table + 1(\si)
        mov r8, r0
        mov r0, sin_table + 1(\ci)
        mov r9, r0
        .endm

; Ready the walk: r2 = |sin ra|, r3 = |cos ra|, r1 = which way the ray steps (bit 0: +x,
; bit 1: +y), rr8 = the player's cell. The hit reads all of these.
        .macro ready flags
        mov r2, r8
        mov r3, r9
        mov r1, #\flags
        clr r8
        mov r0, pidx
        mov r9, r0
        .endm

; The low byte of d * s / 256, d in rr4 and s in register \s, into r13: how far the ray
; has gone along the other axis, in 256ths of a cell (whole cells don't matter). Uses
; rr10, rr12.
        .macro along s
        clr r10
        mov r11, r5
        mult rr10, \s
        clr r12
        mov r13, r4
        mult rr12, \s
        add r13, r10
        .endm

; Cast every ray into `heights`, then place the sprites (`project`), unless the player
; hasn't moved or turned since the last cast: then only place the sprites, if one moved
; (`spr_moved`). Changes every register.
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
        mov r0, spr_moved
        cmp r0, #0
        br z, .still
        jmp project
.still: ret
.moved: movw rr0, px
        movw cast_x, rr0
        movw rr0, py
        movw cast_y, rr0
        mov r3, pa
        mov cast_a, r3
        clr r2
        mult rr2, #16
        movw pa16, rr2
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
        mov r3, ray_ofs_lo(rr14) ; rr2 = 2 * ra = pa16 + 2 * ray_ofs (the tables hold it doubled)
        mov r2, ray_ofs_hi(rr14)
        movw rr0, pa16
        addw rr2, rr0
        mov r1, r2              ; r1 = q * 2: ra's bits 9-10
        srl r1
        and r1, #6
        and r2, #3              ; rr2 = 2r, rr6 = 2 (512 - r): offsets into sec_table
        movw rr6, #1024         ;   and sin_table
        subw rr6, rr2
        jmp @quadrants(r1)

quadrants:
        .dw quad0, quad1, quad2, quad3

; 0-90 degrees: +x, +y. deltaX = sec r, deltaY = csc r.
quad0:  movw rr10, sec_table(rr2)
        movw rr12, sec_table(rr6)
        trig rr2, rr6
        mov r1, fxn
        side_pos rr4, r4, r5, r10, r11, rr10
        mov r1, fyn
        side_pos rr6, r6, r7, r12, r13, rr12
        ready 3
        dda 1, 16, walk0

; 90-180: -x, +y. deltaX = csc r, deltaY = sec r.
quad1:  movw rr10, sec_table(rr6)
        movw rr12, sec_table(rr2)
        trig rr6, rr2
        mov r1, fx
        frac rr4, r4, r5, r10, r11
        mov r1, fyn
        side_pos rr6, r6, r7, r12, r13, rr12
        ready 2
        dda $FF, 16, walk1

; 180-270: -x, -y. deltaX = sec r, deltaY = csc r.
quad2:  movw rr10, sec_table(rr2)
        movw rr12, sec_table(rr6)
        trig rr2, rr6
        mov r1, fx
        frac rr4, r4, r5, r10, r11
        mov r1, fy
        frac rr6, r6, r7, r12, r13
        ready 0
        dda $FF, $F0, walk2

; 270-360: +x, -y. deltaX = csc r, deltaY = sec r.
quad3:  movw rr10, sec_table(rr6)
        movw rr12, sec_table(rr2)
        trig rr6, rr2
        mov r1, fxn
        side_pos rr4, r4, r5, r10, r11, rr10
        mov r1, fy
        frac rr6, r6, r7, r12, r13
        ready 1
        dda 1, $F0, walk3

; The ray hit an x side (a north-south face, light) at sideX - deltaX, or a y side (an
; east-west face, dark) at sideY - deltaY: the distance along the ray into rr4, the wall's
; type into r7. Where along the face it hit is the player's fraction on the other axis
; plus or minus d * |sin| (or |cos|): its top 3 bits are the texel column, turned round
; (255 - f) on the faces seen looking -x or +y, so every face reads left to right. The
; texel column and type go into r9 (`texcols`), the shade into r8. A door's cell goes to
; `door_x` or `door_y`, with the walk's registers as they are.
hit_x:  subw rr4, rr10
        mov r0, GAME_MAP(rr8)
        bbc r0, #7, .wall
        jmp door_x
.wall:  mov r7, r0
        along r2                ; y moves d * |sin ra|
        mov r0, fy
        bbc r1, #1, .north
        add r0, r13
        br face_x
.north: sub r0, r13
face_x: bbs r1, #0, .shade      ; looking +x: as it is
        com r0
.shade: clr r8
        br texel
hit_y:  subw rr6, rr12
        mov r0, GAME_MAP(rr8)
        bbc r0, #7, .wall
        jmp door_y
.wall:  movw rr4, rr6
        mov r7, r0
        along r3                ; x moves d * |cos ra|
        mov r0, fx
        bbc r1, #0, .west
        add r0, r13
        br face_y
.west:  sub r0, r13
face_y: bbc r1, #1, .shade      ; looking -y: as it is
        com r0
.shade: mov r8, #$80
texel:  mov hit_f, r0            ; (for the odd ray between: `store`)
        mov r1, r9
        mov hit_cell, r1
        swap r0                 ; u = f >> 5
        srl r0
        and r0, #7
        dec r7                  ; | (type - 1) << 3
        sll r7
        sll r7
        sll r7
        or r0, r7
        mov r9, r0

; Make the distance perpendicular to the view (d - d * k / 256, k from ray_k): the fisheye
; fix. (Fixing the half-height instead, with one multiply, saves 4% of a frame but rounds
; flat walls into steps.)
perp:   mov r1, ray_k(rr14)
        cmp r1, #0
        br z, hh_lookup
        frac rr6, r6, r7, r4, r5
        subw rr4, rr6

; The half-height for distance rr4 (8.8) into r0, from four tables by range: under 1
; cell by 1/256ths (hh_close), [1, 4) cells by 1/64ths (hh_near), [4, 16) by 1/16ths
; (hh_far), [16, 64) by 1/4ths (hh_far2); beyond, 1. At most MAX_H (127): a wall taller
; than the screen shows the middle of its texture.
hh_lookup:
        cmp r4, #0
        br nz, .near
        mov r0, hh_close(rr4)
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

; Store the half-height r0 and shade r8 as this ray's `heights` byte, r9 as its `texcols`
; byte; on to the next ray. The rays go 0, 2, 1?, 4, 3?, ... 98, 97?, 99: after even ray e,
; the odd ray before it is cast (r15 e - 1, then on to e + 2) unless rays e - 2 and e hit
; the same face (the same cell, shade and type, not a door's frame): then its half-height
; is theirs halved, and its texel column from the mean of their places across the face.
        .if RAYS % 2
        .error "the rays are cast in pairs"
        .endif
store:  or r0, r8
        mov heights(rr14), r0
        mov r2, r9
        mov texcols(rr14), r2
        bbc r15, #0, .even
        cmp r15, #RAYS - 1      ; an odd ray cast: the last, or on to the even after next
        jmp z, project          ;   (and place the sprites)
        add r15, #3
        cmp r15, #RAYS
        br nz, .go
        dec r15                 ; (after 97, 99)
.go:    jmp cast_ray
.even:  cmp r15, #0
        br z, .keep             ; ray 0: none before it
        mov r1, hit_cell        ; r0, r2: ray e's bytes; r1, r3: e - 2's
        mov r3, prev_cell
        cmp r1, r3
        br nz, .full
        mov r1, heights - 2(rr14)
        mov r3, r0
        xor r3, r1
        bbs r3, #7, .full       ; the other shade
        mov r3, texcols - 2(rr14)
        xor r3, r2
        and r3, #$78
        br nz, .full            ; another type
        mov r3, r2
        and r3, #$78            ; r3 = the type's bits
        cmp r3, #(FRAME_TYPE - 1) << 3
        br z, .full             ; a door's frame (its two faces share the door's cell)
        mov r4, r0
        and r4, #$80
        and r0, #$7F
        and r1, #$7F
        add r0, r1
        srl r0
        or r0, r4
        mov heights - 1(rr14), r0
        mov r0, hit_f           ; u = ((f + f') / 2) >> 5
        mov r1, prev_f
        add r0, r1
        rrc r0
        swap r0
        srl r0
        and r0, #7
        or r0, r3
        mov texcols - 1(rr14), r0
.keep:  mov r0, hit_cell
        mov prev_cell, r0
        mov r0, hit_f
        mov prev_f, r0
        cmp r15, #RAYS - 2
        br z, .last
        add r15, #2             ; the next even ray
        jmp cast_ray
.last:  inc r15                 ; then the last, odd
        jmp cast_ray
.full:  mov r0, hit_cell        ; cast the odd ray before (e - 2's no longer needed)
        mov prev_cell, r0
        mov r0, hit_f
        mov prev_f, r0
        dec r15
        jmp cast_ray

; A door is set into the middle of its cell, as Wolfenstein's: every door has walls on two
; opposite sides (tools/tables.py checks), so a ray enters its cell by an open face and meets
; the door's plane half a step on, at d + delta / 2, unless it crosses one of the side faces
; first. The door slides open towards the far end (f 255): f is the open part below dopen,
; where the ray goes on (the whole door once dopen is $FF), and the rest shows the door's
; texture from its edge, f - dopen. A ray going on that leaves the cell by a side face hits
; the wall there (always one: the open faces are the other two): it shows the door's frame
; (FRAME_TYPE). In: r0 = f, r7 = DOOR_CELL + the
; door. Out: a hit, r0 = f - dopen and r7 = DOOR_TYPE, or on to .pass. Uses rr10.
        .macro door_test
        clr r10
        mov r11, r7
        and r11, #$7F
        mov r7, dopen(rr10)
        cmp r7, #$FF
        br z, .pass
        cmp r0, r7
        br c, .pass
        sub r0, r7
        mov r7, #DOOR_TYPE
        .endm

; Entered by an x face (rr4 = d, rr6 = sideY, rr10 = deltaX, rr12 = deltaY): the door's
; plane runs north-south.
door_x: movw sv4, rr6           ; keep the walk
        movw sv10, rr10
        movw sv12, rr12
        movw svd, rr4
        movw rr6, rr10          ; the plane: d + deltaX / 2
        srl r6
        rrc r7
        addw rr6, rr4
        movw rr10, sv4
        cmpw rr6, rr10
        br nc, .pass            ; the side's crossing first: no door
        movw rr4, rr6
        along r2                ; y moves d * |sin ra|
        mov r0, fy
        bbc r1, #1, .north
        add r0, r13
        br .test
.north: sub r0, r13
.test:  mov r7, GAME_MAP(rr8)
        door_test
        jmp face_x
.pass:  movw rr4, svd           ; on: the walk as it was, past this cell's x crossing
        movw rr10, sv10
        addw rr4, rr10
        movw rr12, sv12
        movw rr6, sv4
        cmpw rr4, rr6
        jmp c, resume           ; it crosses x next: out by the far face
        movw rr4, rr6           ; y next: the wall beside (entered by an x face, the door
        mov r7, #FRAME_TYPE     ;   has walls north and south), the frame, at sideY
        along r3                ; x moves d * |cos ra|
        mov r0, fx
        bbc r1, #0, .west
        add r0, r13
        jmp face_y
.west:  sub r0, r13
        jmp face_y

; Entered by a y face (rr6 = d, rr4 = sideX): the door's plane runs east-west.
door_y: movw sv4, rr4
        movw sv10, rr10
        movw sv12, rr12
        movw svd, rr6
        movw rr4, rr12          ; the plane: d + deltaY / 2
        srl r4
        rrc r5
        addw rr4, rr6
        movw rr10, sv4
        cmpw rr4, rr10
        br nc, .pass
        along r3
        mov r0, fx
        bbc r1, #0, .west
        add r0, r13
        br .test
.west:  sub r0, r13
.test:  mov r7, GAME_MAP(rr8)
        door_test
        jmp face_y
.pass:  movw rr6, svd
        movw rr12, sv12
        addw rr6, rr12
        movw rr10, sv10
        movw rr4, sv4
        cmpw rr4, rr6
        jmp nc, resume          ; it crosses y next: out by the far face
        mov r7, #FRAME_TYPE     ; x next: the wall beside (west or east), the frame, at sideX
        along r2
        mov r0, fy
        bbc r1, #1, .north
        add r0, r13
        jmp face_x
.north: sub r0, r13
        jmp face_x
resume: clr r0                  ; the walk for the ray's way (r1: bit 0 +x, bit 1 +y),
        bbs r1, #0, .east       ;   by bit tests: every register is the walk's
        bbs r1, #1, .q1
        jmp walk2
.q1:    jmp walk1
.east:  bbs r1, #1, .q0
        jmp walk3
.q0:    jmp walk0
