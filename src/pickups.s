; Pickups: a map's '+' (a health pack: HEAL health), '*' (a box of AMMO_BOX rounds) and 'K'
; (a key, for the locked doors: src/doors.s), sprites lying on the floor, walked over:
; within PICK_REACH of the player on both axes, one is taken if it is any use (health under
; HP_MAX, rounds under AMMO_MAX, a key always), up to the most.
; Taken, its type becomes 0 and it is no longer placed on the view (`project`); `restart`
; lays them out again. Their strips stop at PICK_H: nearer, one is drawn that tall.

; One tick, after the walk. Uses r0-r9.
pickups:
        clr r8                  ; rr8 = k
        clr r9
        clr r4                  ; rr4 = 2k
        clr r5
.k:     mov r0, nspr
        cmp r9, r0
        jmp z, .done
        mov r0, stype(rr8)
        cmp r0, #PICK_TYPE
        jmp c, .next            ; no pickup, or taken (0)
        movw rr6, px            ; near enough on both axes?
        movw rr2, spx(rr4)
        subw rr6, rr2
        abs6
        cmpw rr6, #PICK_REACH
        jmp nc, .next
        movw rr6, py
        movw rr2, spy(rr4)
        subw rr6, rr2
        abs6
        cmpw rr6, #PICK_REACH
        jmp nc, .next
        cmp r0, #PICK_TYPE
        br nz, .ammo
        mov r1, hp              ; a health pack
        cmp r1, #HP_MAX
        br nc, .next            ; whole: it stays
        add r1, #HEAL
        cmp r1, #HP_MAX + 1
        br c, .hp
        mov r1, #HP_MAX
.hp:    mov hp, r1
        br .taken
.ammo:  cmp r0, #PICK_KEY
        br z, .key
        mov r1, ammo            ; a box of rounds
        cmp r1, #AMMO_MAX
        br nc, .next            ; full: it stays
        add r1, #AMMO_BOX
        cmp r1, #AMMO_MAX + 1
        br c, .am
        mov r1, #AMMO_MAX
.am:    mov ammo, r1
        br .taken
.key:   mov r0, keys            ; a key: always of use
        inc r0
        mov keys, r0
.taken: clr r0
        mov stype(rr8), r0
        mov r0, #1
        mov spr_moved, r0
        mov r0, #SFX_PICKUP
        call play_sfx
.next:  inc r9
        add r5, #2
        jmp .k
.done:  ret
