; Pickups: a map's '+' (a health pack: HEAL health), '*' (a box of AMMO_BOX rounds) and 'K'
; (a key, for the locked doors: src/doors.s), things lying on the floor (the map's list,
; MAP_THINGS), walked over: within PICK_REACH of the player on both axes, one is taken if
; it is any use (health under HP_MAX, rounds under AMMO_MAX, a key always), up to the most.
; Taken, its bit in `taken` is set and it is no longer placed on the view (`project`);
; `restart` lays them out again.

; One tick, after the walk. Uses r0-r9.
pickups:
        clr r9                  ; r9 = k
        clr r4                  ; rr4 = 3k: its entry in the list
        clr r5
.k:     mov r0, GAME_MAP + MAP_THINGS
        cmp r9, r0
        jmp z, .done
        mov r0, GAME_MAP + MAP_THINGS + 3(rr4)
        cmp r0, #PICK_TYPE
        jmp c, .next            ; scenery
        call bit_of             ; taken?
        mov r6, taken(rr2)
        and r6, r1
        jmp nz, .next
        movw rr6, px            ; near enough on both axes?
        mov r2, GAME_MAP + MAP_THINGS + 1(rr4)
        mov r3, #$80
        subw rr6, rr2
        abs6
        cmpw rr6, #PICK_REACH
        jmp nc, .next
        movw rr6, py
        mov r2, GAME_MAP + MAP_THINGS + 2(rr4)
        mov r3, #$80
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
.taken: call bit_of
        mov r0, taken(rr2)
        or r0, r1
        mov taken(rr2), r0
        mov r0, #1
        mov spr_moved, r0
        mov r0, #SFX_PICKUP
        call play_sfx
.next:  inc r9
        add r5, #3
        jmp .k
.done:  ret

; Thing r9's bit in `taken`: its byte's offset in rr2, its mask in r1. Uses r6, r7.
bit_of: clr r2
        mov r3, r9
        srl r3
        srl r3
        srl r3
        clr r6
        mov r7, r9
        and r7, #7
        mov r1, bit_masks(rr6)
        ret
bit_masks:
        .db 1, 2, 4, 8, 16, 32, 64, 128
