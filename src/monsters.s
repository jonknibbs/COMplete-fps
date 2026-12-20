; Monsters: a map's 'M's and 'N's, sprites (src/sprites.s) that walk. One stands until the
; player sees it (its middle ray drawn over the wall: `sees`) or shoots it; then it walks
; at the player, MON_STEP a tick on each axis, sliding along walls as the player does
; (RADIUS from them; a door stops it until all the way open), never within MON_REACH of the
; player or another monster on both axes at once. Nearer than MON_RANGE on both axes it
; strikes: MON_WINDUP ticks after it comes in range, then every MON_RATE, MON_DAMAGE off the
; player's health (`hp`). At 0 the level starts again (`restart`). B shoots: the nearest
; live monster on the view's middle ray, in front of the wall, loses one of its MON_HP, and
; at 0 lies dead (MON_DEAD: no longer solid). A shot takes a round (src/pickups.s has more).
; tools/model.py has the same steps.
;
; By monster k (the map's list, MAP_MONS): spx, spy (8.8, where it stands), stype (its art),
; mhp (bits 0-6: health, 0 dead; bit 7: awake), mtime (ticks to its next blow), and mslot
; (its view slot, src/sprites.s: $FF when not on the view).

; |rr6|, a signed word.
        .macro abs6
        bbc r6, #7, .p\@
        com r6
        com r7
        incw rr6
.p\@:
        .endm

; The level from its start: the player at start_x, start_y, start_a, whole, with
; START_AMMO rounds and no key; the sprites where the map puts them, the monsters asleep,
; the pickups back; the map's locked doors locked; every door DOOR_START open, still. At boot,
; and when the player's health runs out. Uses r0-r7.
restart:
        call respawn            ; the player (src/coop.s)
        clr r0                  ; no keys; the map's doors locked
        mov keys, r0
        mov r0, GAME_MAP + MAP_LOCKS
        mov locks, r0
        mov r0, GAME_MAP + MAP_DOORS
        mov ndoors, r0
        movw rr0, #dopen
        mov r2, #DOOR_START
.door:  mov (rr0)+, r2
        cmpw rr0, #dopen + MAX_DOORS
        br nz, .door
        clr r2                  ; dmove and dwait: still
.still: mov (rr0)+, r2
        cmpw rr0, #dwait + MAX_DOORS
        br nz, .still
        movw rr0, #$FFFF        ; cast again
        movw cast_x, rr0
; Every monster where the map puts it, as its list says (x and y cells, type): at its cell's
; centre, asleep with its kind's health; the things not taken; and nothing on the view yet.
sprites_init:
        mov r0, GAME_MAP + MAP_MONS
        mov nmon, r0
        clr r2                  ; rr2 = 3k: its entry in the list
        clr r3
        clr r4                  ; rr4 = 2k
        clr r5
        clr r6                  ; rr6 = k
        clr r7
.each:  mov r0, nmon
        cmp r7, r0
        br z, .view
        mov r0, GAME_MAP + MAP_MONS + 1(rr2)
        mov r1, #$80
        movw spx(rr4), rr0
        mov r0, GAME_MAP + MAP_MONS + 2(rr2)
        movw spy(rr4), rr0
        mov r0, GAME_MAP + MAP_MONS + 3(rr2)
        mov stype(rr6), r0
        mov r1, #MK_HP          ; its kind's health
        call stat_of
        mov mhp(rr6), r0
        mov r1, #MON_WINDUP
        mov mtime(rr6), r1
        add r3, #3
        add r5, #2
        inc r7
        br .each
.view:  movw rr0, #sproj        ; nothing on the view
        clr r2
.clr:   mov (rr0)+, r2
        cmpw rr0, #sproj + 4 * VIEW_SLOTS
        br nz, .clr
        movw rr0, #taken        ; no thing taken
.untake:
        mov (rr0)+, r2
        cmpw rr0, #taken + MAX_THINGS / 8
        br nz, .untake
        movw rr0, #mslot        ; no monster on the view
        mov r2, #$FF
.noslot:
        mov (rr0)+, r2
        cmpw rr0, #mslot + MON_SLOTS
        br nz, .noslot
        mov r0, #1              ; place them
        mov spr_moved, r0
        ret

; A player's gun, one tick: the firing frame's time runs down; B fires (`shoot`). Uses
; r0-r7.
fire:   mov r0, gun
        cmp r0, #0
        br z, .b
        dec r0
        mov gun, r0
.b:     mov r0, pad_new
        bbc r0, #PAD_B, .no
        jmp shoot
.no:    ret

; What the player sees, from the last frame drawn: into ev_wake the live monsters asleep on
; its view (bit k: `sees`), into ev_shot the monster B would hit (`aim`). Uses r0-r9.
events: pushw rr14
        clr r0
        mov ev_wake, r0
        movw rr14, #0           ; rr14 = k
        mov r8, #1              ; r8: bit k
.k:     mov r0, nmon
        cmp r15, r0
        br z, .aim
        mov r0, mhp(rr14)
        bbs r0, #7, .next       ; awake already
        and r0, #$7F
        br z, .next             ; no monster, or dead
        push r8
        call sees
        pop r8
        br z, .next
        mov r0, ev_wake
        or r0, r8
        mov ev_wake, r0
.next:  sll r8
        inc r15
        br .k
.aim:   popw rr14
        call aim
        mov ev_shot, r7
        ret

; One tick of the world's monsters: every live one wakes (seen: wake_all), walks and
; strikes. Uses r0-r9.
monsters:
        pushw rr12
        pushw rr14
.walk:  clr r14                 ; rr14 = k
        clr r15
        clr r12                 ; rr12 = 2k
        clr r13
.each:  mov r0, nmon
        cmp r15, r0
        br z, .done
        call mon_one            ; (in co-op, at the nearer player: src/coop.s)
        inc r15
        add r13, #2
        br .each
.done:  popw rr14
        popw rr12
        ret

; Monster k (rr14; rr12 = 2k), one tick. Uses r0-r9.
monster:
        mov r0, mhp(rr14)
        and r0, #$7F
        br nz, .live
        ret                     ; no monster, or dead
.live:  clr r0
        mov mstep, r0
        mov r0, mhp(rr14)
        bbs r0, #7, .x
        mov r0, wake_all        ; seen? bit k
        mov r1, r15
.bit:   cmp r1, #0
        br z, .seen
        srl r0
        dec r1
        br .bit
.seen:  bbs r0, #0, .wake
        ret                     ; asleep, and not seen
.wake:  mov r0, mhp(rr14)
        or r0, #$80
        mov mhp(rr14), r0
.x:     mov r0, stype(rr14)     ; a step towards the player on x, its kind's
        mov r1, #MK_STEP
        call stat_of
        mov mstep_n, r0
        movw rr0, px
        movw rr2, spx(rr12)
        subw rr0, rr2
        call step_of
        cmpw rr4, #0
        br z, .y
        movw rr0, spx(rr12)
        addw rr0, rr4           ; rr0 = the new x
        movw rr2, rr0
        bbs r4, #7, .xl
        addw rr2, #RADIUS       ; the point ahead on x
        br .xp
.xl:    subw rr2, #RADIUS
.xp:    mov r3, spy(rr12)       ; in its row
        push r2
        push r3
        call cell
        pop r3
        pop r2
        br z, .xfree
        call knock              ; a door in the way: it opens it
        br .y
.xfree:
        movw rr2, spy(rr12)
        call crowded
        br nz, .y
        movw spx(rr12), rr0
        mov r0, #1
        mov mstep, r0
.y:     movw rr0, py            ; and on y
        movw rr2, spy(rr12)
        subw rr0, rr2
        call step_of
        cmpw rr4, #0
        br z, .near
        movw rr0, spy(rr12)
        addw rr0, rr4           ; rr0 = the new y
        movw rr2, rr0
        bbs r4, #7, .yl
        addw rr2, #RADIUS
        br .yp
.yl:    subw rr2, #RADIUS
.yp:    mov r3, r2              ; the point's row, in its column
        mov r2, spx(rr12)
        push r2
        push r3
        call cell
        pop r3
        pop r2
        br z, .yfree
        call knock
        br .near
.yfree:
        movw rr2, rr0
        movw rr0, spx(rr12)
        call crowded
        br nz, .near
        movw spy(rr12), rr2
        mov r0, #1
        mov mstep, r0
.near:  movw rr6, px            ; in range of the player on both axes?
        movw rr0, spx(rr12)
        subw rr6, rr0
        abs6
        cmpw rr6, #MON_RANGE
        br nc, .far
        movw rr6, py
        movw rr0, spy(rr12)
        subw rr6, rr0
        abs6
        cmpw rr6, #MON_RANGE
        br nc, .far
        mov r0, mtime(rr14)     ; in range: a blow when its time comes
        dec r0
        br nz, .wait
        mov r0, stype(rr14)     ; its kind's damage
        mov r1, #MK_DAMAGE
        call stat_of
        mov r1, r0
        mov r0, hp
        sub r0, r1
        br nc, .hurt
        clr r0
.hurt:  mov hp, r0
        mov r0, #SFX_OUCH
        call play_sfx
        mov r0, #MON_RATE
.wait:  mov mtime(rr14), r0
        br .frame
.far:   mov r0, #MON_WINDUP     ; out of range: wind up again
        mov mtime(rr14), r0
.frame: mov r2, stype(rr14)     ; its kind's frames from r2
        sub r2, #MON_TYPE
        and r2, #$FC
        add r2, #MON_TYPE
        mov r1, r2              ; its art: striking MON_SHOW ticks after a blow,
        add r1, #MON_ATTACK - MON_TYPE
        mov r0, mtime(rr14)
        cmp r0, #MON_RATE - MON_SHOW + 1
        br nc, .set
        mov r1, r2              ;   walking: its two frames, 8 ticks each,
        mov r0, mstep
        cmp r0, #0
        br z, .set              ;   or standing: the first
        mov r0, tick_now
        bbc r0, #3, .set
        inc r1
.set:   mov r0, stype(rr14)
        cmp r0, r1
        br z, .same
        mov stype(rr14), r1
        mov r0, #1
        mov spr_moved, r0
.same:  mov r0, mstep
        cmp r0, #0
        br z, .done
        mov spr_moved, r0
.done:  ret

; The step towards a signed distance rr0 (8.8): mstep_n (the monster's kind's) its way, or
; 0 within it. Into rr4. Uses r6.
step_of:
        movw rr4, #0
        mov r6, mstep_n
        bbs r0, #7, .neg
        cmp r0, #0
        br nz, .pos             ; 256 or more
        cmp r6, r1
        br nc, .z               ; no further than the step
.pos:   mov r5, r6
        ret
.neg:   cmp r0, #$FF
        br nz, .npos            ; -256 or less
        mov r4, r1              ; |d| = 256 - r1: within the step when r1 + step carries
        add r4, r6
        br c, .z0
.npos:  mov r4, #$FF            ; rr4 = -step
        mov r5, r6
        com r5
        inc r5
        ret
.z0:    clr r4
.z:     ret

; Stat r1 (MK_HP, MK_STEP, MK_DAMAGE) of monster type r0's kind (mon_kinds, by the type's
; kind: (type - MON_TYPE) / MON_FRAMES): into r0. Uses r8, r9.
stat_of:
        sub r0, #MON_TYPE
        and r0, #$FC
        add r0, r1
        clr r8
        mov r9, r0
        mov r0, mon_kinds(rr8)
        ret
        .if MON_FRAMES != 4
        .error "stat_of finds a kind as (type - MON_TYPE) & $FC, 4 bytes a kind"
        .endif

; Z clear when the player sees monster k (rr14): it is on the view (mslot, sproj), and at its
; middle ray the wall is further (shorter) than it. As the last frame placed it. Uses
; r0-r7.
sees:   mov r5, mslot(rr14)     ; its view slot ($FF: not on the view)
        cmp r5, #$FF
        br z, .done             ; (Z set: hidden)
        clr r4                  ; rr4 = 4 * its slot
        sll r5
        sll r5
        mov r0, sproj(rr4)      ; its half-height
        cmp r0, #0
        br z, .done
        mov r1, sproj + 1(rr4)  ; its middle ray: (first + after) / 2
        mov r2, sproj + 2(rr4)
        add r1, r2
        srl r1
        clr r6
        mov r7, r1
        mov r1, heights(rr6)
        and r1, #$7F
        cmp r1, r0
        br c, .done             ; (Z clear: the wall is shorter)
        cmp r0, r0              ; Z set: hidden
.done:  ret

; Z clear when (rr0, rr2) is within MON_REACH of the player on both axes (unless r15 is $FF:
; it is the player's own place), or of a live monster's but monster r15's. Uses r4-r9.
crowded:
        cmp r15, #$FF
        br z, .mons
        movw rr6, px
        subw rr6, rr0
        abs6
        cmpw rr6, #MON_REACH
        br nc, .mons
        movw rr6, py
        subw rr6, rr2
        abs6
        cmpw rr6, #MON_REACH
        br c, .yes
.mons:  clr r8                  ; rr8 = j
        clr r9
        clr r4                  ; rr4 = 2j
        clr r5
.j:     mov r6, nmon
        cmp r9, r6
        br z, .no
        cmp r9, r15
        br z, .next
        mov r6, mhp(rr8)
        and r6, #$7F
        br z, .next
        movw rr6, spx(rr4)
        subw rr6, rr0
        abs6
        cmpw rr6, #MON_REACH
        br nc, .next
        movw rr6, spy(rr4)
        subw rr6, rr2
        abs6
        cmpw rr6, #MON_REACH
        br c, .yes
.next:  inc r9
        add r5, #2
        br .j
.no:    cmp r9, r9              ; Z set: room
        ret
.yes:   mov r6, #1
        cmp r6, #0              ; Z clear: crowded
        ret

; `crowded` for the player walking to (rr0, rr2): a live monster in the way. Keeps r4-r7.
met:    pushw rr4
        pushw rr6
        push r15
        mov r15, #$FF
        call crowded
        pop r15
        popw rr6
        popw rr4
        ret

; Z clear when a live monster stands in cell r1 (y * 16 + x). Uses r0, r2-r6.
mon_in: clr r2                  ; rr2 = k
        clr r3
        clr r4                  ; rr4 = 2k
        clr r5
.k:     mov r0, nmon
        cmp r3, r0
        br z, .no
        mov r0, mhp(rr2)
        and r0, #$7F
        br z, .next
        mov r0, spy(rr4)
        swap r0
        mov r6, spx(rr4)
        or r0, r6
        cmp r0, r1
        br nz, .next
        mov r0, #1
        cmp r0, #0              ; Z clear: there
        ret
.next:  inc r3
        add r5, #2
        br .k
.no:    cmp r3, r3              ; Z set: none
        ret

; B: a shot along the view's middle ray, a round gone (none left: a click, and no shot). The
; monster `aim` found (ev_shot) is hit, if it is still alive: one of its MON_HP off, and
; awake; at 0 it dies. Uses r0-r7.
shoot:  mov r0, ammo
        cmp r0, #0
        br nz, .fire
        mov r0, #SFX_CLICK
        jmp play_sfx
.fire:  dec r0
        mov ammo, r0
        mov r0, #GUN_FLASH      ; the gun fires
        mov gun, r0
        mov r0, #SFX_SHOT
        call play_sfx
        mov r7, ev_shot
        cmp r7, #$FF
        br z, .miss
        clr r2
        mov r3, r7
        mov r0, mhp(rr2)
        and r0, #$7F
        br z, .miss             ; dead since
        mov r0, mhp(rr2)
        dec r0
        or r0, #$80             ; awake now
        mov r1, r0
        and r1, #$7F
        br z, .dead
        mov mhp(rr2), r0
        mov r0, #SFX_HIT
        jmp play_sfx
.dead:  clr r0
        mov mhp(rr2), r0
        mov r0, stype(rr2)      ; its kind's dead frame
        sub r0, #MON_TYPE
        and r0, #$FC
        add r0, #MON_DEAD
        mov stype(rr2), r0
        mov r0, #1
        mov spr_moved, r0
        mov r0, kills
        inc r0
        mov kills, r0
        mov r0, #SFX_KILL
        jmp play_sfx
.miss:  ret

; The monster a shot would hit: of the live monsters on the view's middle ray, in front of
; the wall, the nearest (tallest), as the last frame placed them. Into r7 ($FF: none).
; Uses r0-r7.
aim:    mov r6, heights + RAYS / 2
        and r6, #$7F            ; r6: the tallest so far, the wall's
        mov r7, #$FF            ; r7: its monster ($FF: none)
        clr r2                  ; rr2 = k
        clr r3
.k:     mov r0, nmon
        cmp r3, r0
        br z, .hit
        mov r0, mhp(rr2)
        and r0, #$7F
        br z, .next
        mov r5, mslot(rr2)      ; on the view: rr4 = 4 * its slot
        cmp r5, #$FF
        br z, .next
        clr r4
        sll r5
        sll r5
        mov r0, sproj + 1(rr4)  ; its first ray at the middle or left of it
        cmp r0, #RAYS / 2 + 1
        br nc, .next
        mov r0, sproj + 2(rr4)  ; and the ray after its last right of it
        cmp r0, #RAYS / 2 + 1
        br c, .next
        mov r0, sproj(rr4)
        cmp r6, r0
        br nc, .next            ; no nearer
        mov r6, r0
        mov r7, r3
.next:  inc r3
        br .k
.hit:   ret
