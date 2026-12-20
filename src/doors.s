; Doors: a map's `D` cells, which slide open sideways when the player presses A facing one
; from the next cell, stay open DOOR_WAIT ticks and slide shut, unless the player or a
; monster stands in the doorway. The rays see a door's closed part (src/cast.s), walking sees it as a wall
; until it is all the way open (`cell` in src/view.s). One tick of it a tick (`update`).
;
; A door's state, by its number: dopen (0 shut .. $FF open, 1/256 cells) and dmove (0
; still, 1 opening, 2 open and waiting dwait more ticks, 3 closing). Any change to dopen
; makes the next frame cast again.

; The step to the cell ahead, by the way the player faces: east, south, west, north.
ahead:  .db 1, 16, $FF, $F0

; The cell ahead (the way faced, to the nearest quarter turn) in rr8 (y * 16 + x). Uses
; r0-r5.
cell_ahead:
        mov r5, pa              ; (pa + 32) / 64
        add r5, #32
        swap r5
        srl r5
        srl r5
        and r5, #3
        clr r4
        mov r1, ahead(rr4)
        mov r0, py              ; the player's cell
        swap r0
        mov r2, px
        or r0, r2
        add r0, r1              ; the cell ahead
        clr r8
        mov r9, r0
        ret

; Z set when the cell ahead is the exit. Uses r0-r5, rr8.
exit_ahead:
        call cell_ahead
        mov r0, GAME_MAP(rr8)
        cmp r0, #EXIT_TYPE
        ret

; The door in the cell ahead: Z clear and its number in r9 (r8 0), or Z set when that cell
; is no door. Uses r0-r5, rr8.
door_ahead:
        call cell_ahead
        mov r0, GAME_MAP + MAP_SOLID(rr8)
        and r0, #$80
        br z, .none
        mov r0, GAME_MAP + MAP_SOLID(rr8)
        and r0, #$7F
        mov r9, r0
        cmp r0, #$FF            ; (clears Z)
.none:  ret

; A at the exit ends the level (src/title.s, `finish`). A opens the door ahead (with its
; slide sound; open, it waits its whole time again); a locked one only with a key, which
; unlocks it for good (else it rattles, SFX_LOCKED). Then (`door_ticks`) every door moves
; one tick on, with a clunk when it stops.
door_use:
        mov r0, pad_new
        bbc r0, #PAD_A, .tick
        call exit_ahead
        br nz, .door
        jmp finish
.door:  call door_ahead
        br z, .tick
        call lock_of            ; locked: a key unlocks it for good, or it rattles
        br z, .free
        mov r0, keys
        cmp r0, #0
        br nz, .unlock
        mov r0, #SFX_LOCKED
        call play_sfx
        br .tick
.unlock:
        mov r0, locks
        com r1
        and r0, r1
        mov locks, r0
.free:  mov r0, dmove(rr8)
        cmp r0, #1
        br z, .tick             ; opening already
        cmp r0, #2
        br nz, .start
        mov r0, #DOOR_WAIT      ; open: wait again
        mov dwait(rr8), r0
        br .tick
.start: jmp start_open           ; shut or shutting: open
.tick:  ret

; Every door one tick on. Uses r0-r9.
door_ticks:
        clr r8                  ; rr8 = the door
        clr r9
.each:  mov r0, ndoors
        cmp r9, r0
        br nz, .one
        ret
.one:   mov r0, dmove(rr8)
        cmp r0, #1
        br z, .opening
        cmp r0, #2
        br z, .waiting
        cmp r0, #3
        br z, .closing
.next:  inc r9
        br .each
.opening:
        mov r0, dopen(rr8)
        add r0, #DOOR_STEP
        br c, .open
        cmp r0, #$FF
        br z, .open
        mov dopen(rr8), r0
        call recast
        br .next
.open:  mov r0, #$FF            ; all the way: passable, for DOOR_WAIT ticks
        mov dopen(rr8), r0
        mov r0, #2
        mov dmove(rr8), r0
        mov r0, #DOOR_WAIT
        mov dwait(rr8), r0
        call recast
        mov r0, #SFX_CLUNK
        call play_sfx
        br .next
.waiting:
        mov r0, dwait(rr8)
        dec r0
        mov dwait(rr8), r0
        br nz, .next
        mov r0, py              ; time: shut, unless the player is in the doorway
        swap r0
        mov r1, px
        or r0, r1
        mov r1, GAME_MAP + MAP_DOORS + 1(rr8)
        cmp r0, r1
        br z, .again
        call other_in           ; or the other player (co-op: src/coop.s)
        br nz, .again
        call mon_in             ; or a monster
        br z, .shut
.again: mov r0, #1              ; then try again next tick
        mov dwait(rr8), r0
        br .next
.shut:  mov r0, #3
        mov dmove(rr8), r0
        mov r0, #SFX_SLIDE
        call play_sfx
        jmp .next
.closing:
        mov r0, dopen(rr8)
        sub r0, #DOOR_STEP
        br c, .closed
        br z, .closed
        mov dopen(rr8), r0
        call recast
        jmp .next
.closed:
        clr r0
        mov dopen(rr8), r0
        mov dmove(rr8), r0
        call recast
        mov r0, #SFX_CLUNK
        call play_sfx
        jmp .next

; Door rr8 starts to open, with its slide sound. Uses r0-r3.
start_open:
        mov r0, #1
        mov dmove(rr8), r0
        mov r0, #SFX_SLIDE
        jmp play_sfx

; A monster's step stopped in cell (r2 x, r3 y): if it is a door, shut or closing and not
; locked, the monster opens it (it walks on once the door is all the way open). Uses
; r0-r3, r8, r9.
knock:  mov r9, r3
        swap r9
        or r9, r2
        clr r8
        mov r0, GAME_MAP + MAP_SOLID(rr8)
        bbc r0, #7, .no
        and r0, #$7F
        mov r9, r0
        call lock_of
        br nz, .no              ; locked: it stays shut
        mov r0, dmove(rr8)
        cmp r0, #0
        br z, start_open
        cmp r0, #3
        br z, start_open
.no:    ret

; Z clear when door r9 is still locked (`locks`); r1 its bit. Uses r0, r1.
lock_of:
        mov r1, #1
        mov r0, r9
.shift: cmp r0, #0
        br z, .bit
        sll r1
        dec r0
        br .shift
.bit:   mov r0, locks
        and r0, r1
        ret

; Make the next frame cast again, though the player hasn't moved. Uses rr0.
recast: movw rr0, #$FFFF
        movw cast_x, rr0
        ret
