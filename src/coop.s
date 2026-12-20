; Co-op: two players on one level, a console each, joined by the link cable. Both consoles
; run the same steps of the game (lockstep): each step every player's events (its buttons,
; the monsters its view shows, the monster its shot would hit: `events`) go in, player 1's
; first (`role` 0), and come out the same on both, so only the events cross the cable: a
; frame of FRAME bytes a player a step (`tx_frame`: a tag, the step, the events, a check).
; A byte lost, added or changed on the way fails the frame's check: the receiver slides
; along a byte at a time until a whole frame checks again (`rx_events`). A frame missed
; (one for a later step than the next comes, or none for NAK_WAIT ticks) is asked for again
; (`nak`: a NAK frame and the step wanted, at most every NAK_EVERY ticks); the other sends
; its frames again from that step (`resend`, from the RING steps' events it keeps), the
; repeats of ones already in dropped. Only a step no longer kept fails the link (`rx_err`).
; Each console keeps a checksum of the game after each step (`sums`): play tests compare
; the two consoles' (tools/playtest.py). A console sends its player's events for step
; s + DELAY as it runs step s, and runs a step only once it has the other's for it: the
; slower console sets the pace for both (`coop_update`). Nothing a console draws feeds back
; into the game but through its own events.
;
; Each console keeps its own player in the usual place (px, py, ...: what the view and the
; HUD show) and the other's in `other`; a step puts player 1 in the usual place (`trade`), runs
; each phase of the tick for player 1, then for player 2 (swapped in), the world's between
; them, and puts its own player back. Monsters go for the nearer player; health run out, a
; player starts again at the level's start (`respawn`), the level going on; at the exit,
; both go on to the next level. Menu on either console takes both back to the title. A
; level's card and the intermission (src/title.s, with CARDS) are steps too: the card's
; count is in steps, and either player's A goes on (`card_go`), so both go on together.
;
; Linking (the title's 2 PLAYERS, EXTRA RAM on: `link_open`): each console sends HELLO and a
; number (`nonce`) every HELLO_EVERY ticks; on the other's number it knows its role (the
; higher number is player 1), sends READY and its number once, and stops; with the other's
; READY too, both start the first level. The same number on both: the link fails (back to
; the title, to try again). The UART runs at about 22 kbaud from Timer0, its interrupt
; (`link_irq`, src/engine.s) filling `rx_buf` and sending `tx_buf`. Nothing from the other
; for LINK_LOST ticks: the link is lost, back to the title.

FRAME = 6                       ; a frame's bytes on the cable: tag, step, 3 events, check
TAG_EV = $C3                    ; a frame's tag: a step's events,
TAG_NAK = $3C                   ;   or asking for the other's again from the step (events 0)
NAK_WAIT = 12                   ; ticks waiting for the other's frame before asking again,
NAK_EVERY = 20                  ;   and ticks at least between asking
LINK_HELLO = $A5
LINK_READY = $5A
HELLO_EVERY = 30                ; ticks between HELLOs
DELAY = 2                       ; steps between a console sending its events and their step
LINK_LOST = 240                 ; ticks waiting for the other: the link is lost
SHOT_NONE = 8                   ; an event's shot: no monster
EV_QUIT = 7                     ;   and its bit for Menu
UART_VECTOR = $0100             ; the RAM vector the BIOS's UART stub calls through,
UART_BANK = $A5                 ;   and the bank it maps at MMU2 first
URTC_ON = $1C                   ; the UART: send and receive, 8 bits, no parity, 1 stop bit
TM0_ON = $80                    ; Timer0, the UART's clock: on, prescaler 0,
TM0_BAUD = 7                    ;   7 steps a 32nd of a bit: 22.3 kbaud (as the BIOS's fastest)

; The other player's state: the bytes `trade` exchanges with `other`, in its order.
swap_list:
        .dw px, px + 1, py, py + 1, pa, hp, ammo, gun, stride, blocked
        .dw ox, ox + 1, oy, oy + 1, pad, pad_new
OTHER_PX = other                ; where the other's x, y and health are, in `other`
OTHER_PY = other + 2
OTHER_HP = other + 5
        .if OTHER_N != 16
        .error "swap_list: OTHER_N bytes"
        .endif

; This console's player and the other's: what each holds swapped. Uses r0-r7.
trade:  movw rr4, #swap_list
        movw rr6, #other
.n:     mov r0, (rr4)+
        mov r1, (rr4)+
        mov r2, @rr0
        mov r3, @rr6
        mov @rr0, r3
        mov (rr6)+, r2
        cmpw rr6, #other + OTHER_N
        br nz, .n
        ret

; ----------------------------------------------------------------- the link
; Open it: EXTRA RAM's part cleared, the UART's interrupt ours, the UART on, HELLO next tick.
; Uses r0-r7.
link_open:
        call xram_clear
        movw rr0, UART_VECTOR
        movw uart_vec, rr0
        mov r0, UART_BANK
        mov uart_bank, r0
        call console_bios       ; its stub calls the handler; the open BIOS's jumps to it
        br nz, .open            ;   (src/engine.s)
        movw rr2, #link_irq_call
        br .set
.open:  movw rr2, #link_irq
.set:   di
        movw UART_VECTOR, rr2
        mov UART_BANK, #bank(link_irq)
        mov TM0D, #TM0_BAUD     ; the limit first: writing TM0C restarts the count
        mov TM0C, #TM0_ON
        mov URTC, #URTC_ON
        mov r0, URTR            ; nothing waiting, no errors
        mov r0, URTS
        bset IE0, #3            ; the UART's interrupt (IE0_UART)
        ei
        mov r0, ticks           ; this console's number: the tick A was pressed on (two
        mov nonce, r0           ;   players never press it together but 1 time in 256)
        mov r0, #1
        mov link_st, r0
        mov hello_t, r0
        ret

; Shut it: the UART off, its interrupt the BIOS's again; co-op over. Uses r0-r1.
link_close:
        mov r0, link_st
        cmp r0, #0
        br z, .done
        di
        bclr IE0, #3            ; (IE0_UART)
        clr URTC
        clr TM0C
        movw rr0, uart_vec
        movw UART_VECTOR, rr0
        mov r0, uart_bank
        mov UART_BANK, r0
        ei
        clr r0
        mov link_st, r0
.done:  clr r0
        mov coop, r0
        ret

; Byte r0 out: queued, and sent now if the UART is idle; dropped if TX_N are waiting (the
; frame fails its check: asked for again). Uses r0-r3.
tx_put: di
        clr r2
        mov r3, tx_head
        mov r1, r3
        inc r1
        and r1, #TX_N - 1
        cmp r1, tx_tail
        br z, .busy
        mov tx_buf(rr2), r0
        mov tx_head, r1
        bbc URTS, #1, .busy     ; sending: its interrupt sends the rest
        mov r3, tx_tail
        mov r0, tx_buf(rr2)
        mov URTT, r0
        inc r3
        and r3, #TX_N - 1
        mov tx_tail, r3
.busy:  ei
        ret

; The next byte in, into r0: Z set when there is none. Uses r0-r3.
rx_get: mov r3, rx_tail
        mov r0, rx_head
        cmp r0, r3
        br z, .none
        clr r2
        mov r0, rx_buf(rr2)
        inc r3
        and r3, #RX_N - 1
        mov rx_tail, r3
        cmp r3, #$FF            ; (Z clear)
.none:  ret

; HELLO or READY and this console's number, r0 the tag. Uses r0-r3.
hs_send:
        call tx_put
        mov r0, nonce
        jmp tx_put

; One tick of the 2 PLAYERS screen (mode 3): B goes back; the handshake. Uses r0-r9.
link_tick:
        call read_input
        clr r0                  ; Menu does nothing here
        mov quit, r0
        mov r0, pad_new
        bbc r0, #PAD_B, .hs
        call link_close
        mov r0, #1
        mov mode, r0
        mov r0, #SFX_CLICK
        call play_sfx
        jmp sound_tick
.hs:    call rx_get             ; the other's HELLO or READY: tag, then number
        br z, .hello
        mov r1, hs_tag
        cmp r1, #0
        br nz, .num
        mov hs_tag, r0          ; a tag (anything else is dropped)
        cmp r0, #LINK_HELLO
        br z, .hs
        cmp r0, #LINK_READY
        br z, .hs
        clr r0
        mov hs_tag, r0
        br .hs
.num:   clr r2                  ; its number: the tag done with
        mov hs_tag, r2
        mov r2, nonce
        cmp r0, r2
        br nz, .role
        call link_close         ; the same number: try again
        mov r0, #1
        mov mode, r0
        mov r0, #SFX_LOCKED
        call play_sfx
        jmp sound_tick
.role:  clr r3                  ; the higher number goes first
        cmp r2, r0
        br nc, .first
        inc r3
.first: mov role, r3
        cmp r1, #LINK_READY
        br nz, .ready
        mov r0, #1
        mov got_ready, r0
.ready: mov r0, link_st         ; READY once
        cmp r0, #1
        br nz, .both
        mov r0, #2
        mov link_st, r0
        mov r0, #LINK_READY
        call hs_send
.both:  mov r0, got_ready       ; both READY: play (what comes next is events)
        cmp r0, #0
        br z, .hs
        mov r0, #3
        mov link_st, r0
        jmp coop_start
.hello: mov r0, link_st         ; seeking: HELLO every HELLO_EVERY ticks
        cmp r0, #1
        br nz, .snd
        mov r0, hello_t
        dec r0
        br nz, .wait
        mov r0, #LINK_HELLO
        call hs_send
        mov r0, #HELLO_EVERY
.wait:  mov hello_t, r0
.snd:   jmp sound_tick

; Draw the 2 PLAYERS screen. Uses r0-r7.
link_draw:
        mov DMBR, #NOTICE_LINK
        clr r2
        clr r3
        mov r4, #SCREEN_W - 1
        mov r5, #SCREEN_H - 1
        clr r6
        clr r7
        jmp image

; ----------------------------------------------------------------- the game
; Linked: the first level, both players at its start; the first DELAY steps' events none.
; Uses r0-r9.
coop_start:
        mov r0, #1
        mov coop, r0
        mov r0, #COOP_LEVEL     ; (0 but in test carts)
        mov level, r0
        clr r0
        mov step, r0
        mov r0, #DELAY
        mov my_n, r0
        mov their_n, r0
        mov r0, #SHOT_NONE
        mov my_in + 2, r0
        mov my_in + 5, r0
        mov their_in + 2, r0
        mov their_in + 5, r0
        call play_level         ; this console's player, and the level
        .if COOP_X              ; (test carts: their own start)
        movw rr0, #COOP_X
        movw start_x, rr0
        movw rr0, #COOP_Y
        movw start_y, rr0
        mov r0, #COOP_A
        mov start_a, r0
        call restart
        .endif
        call trade               ; and the other's
        call respawn
        jmp trade

; Co-op's tick (`update`, mode 0): the other's events taken in; this console's sent for
; step + DELAY; the step run if the other's are here, else wait (LINK_LOST ticks of it: the
; link is lost, back to the title). Uses r0-r9.
coop_update:
        mov r0, nak_t           ; (ticks to the next NAK allowed)
        cmp r0, #0
        br z, .rx
        dec r0
        mov nak_t, r0
.rx:    call rx_events
        mov r0, rx_err          ; a step asked for no longer kept: the games can't stay the
        cmp r0, #0              ;   same: the link has failed
        jmp nz, .lost
        mov r0, my_n            ; this console's for step + DELAY, once
        mov r1, step
        sub r0, r1
        cmp r0, #DELAY
        br nz, .run
        call send_events
.run:   mov r0, their_n         ; the other's for this step?
        mov r1, step
        cmp r0, r1
        br nz, .step
        mov r0, stall_t         ; no: wait
        inc r0
        mov stall_t, r0
        cmp r0, #LINK_LOST
        br z, .lost
        cmp r0, #NAK_WAIT       ; long enough: it may be lost, ask again
        br c, .wait
        jmp nak
.wait:  ret
.lost:  call link_close
        mov r0, #SFX_LOCKED
        call play_sfx
        jmp to_title
.step:  clr r0
        mov stall_t, r0
        jmp coop_step

; The other's frames, as they come in (`rx_part`, FRAME bytes): one that fails its check
; (`frame_ok`), a byte lost, added or changed, slides along a byte (counted in rx_bad). A
; step's events, for the next step: into their_in (3 bytes a step); for a later one: one
; before it missed, asked for again (`nak`); for an earlier one: a repeat, dropped. A NAK:
; this console's again from its step (`resend`). Uses r0-r7.
rx_events:
        call rx_get
        jmp z, .done
        clr r4
        mov r5, rx_got
        mov rx_part(rr4), r0
        inc r5
        mov rx_got, r5
        cmp r5, #FRAME
        br nz, rx_events
        call frame_ok
        br z, .frame
        clr r4                  ; not a frame: a byte on
        mov r5, #1
.slide: mov r0, rx_part(rr4)
        mov rx_part - 1(rr4), r0
        inc r5
        cmp r5, #FRAME
        br nz, .slide
        mov r0, #FRAME - 1
        mov rx_got, r0
        mov r0, rx_bad
        inc r0
        mov rx_bad, r0
        br rx_events
.frame: clr r0
        mov rx_got, r0
        mov r0, rx_part
        cmp r0, #TAG_NAK
        br nz, .ev
        call resend
        br rx_events
.ev:    mov r0, rx_part + 1     ; for the step expected?
        mov r1, their_n
        sub r0, r1
        br z, .keep
        bbs r0, #7, rx_events   ; an earlier step's: a repeat
        call nak                ; a later's: the one expected missed
        br rx_events
.keep:  clr r4                  ; rr4 = 3 * (their_n % RING)
        mov r5, their_n
        and r5, #RING - 1
        mult rr4, #3
        mov r0, rx_part + 2
        mov their_in(rr4), r0
        mov r0, rx_part + 3
        mov their_in + 1(rr4), r0
        mov r0, rx_part + 4
        mov their_in + 2(rr4), r0
        mov r0, their_n
        inc r0
        mov their_n, r0
        jmp rx_events
.done:  ret

; rx_part a frame? Z set if so: a tag known, the check right. Uses r0-r4.
frame_ok:
        mov r0, rx_part
        cmp r0, #TAG_EV
        br z, .sum
        cmp r0, #TAG_NAK
        br nz, .no
.sum:   movw rr0, #rx_part
        call fsum
        mov r0, rx_part + FRAME - 1
        cmp r0, r2
.no:    ret

; The check of the FRAME - 1 bytes at rr0, into r2: each rotated in, then added (as
; tools/check.py's). Uses r0-r4.
fsum:   clr r2
        mov r3, #FRAME - 1
.b:     rl r2
        mov r4, (rr0)+
        add r2, r4
        dbnz r3, .b
        ret

; tx_part out, its check made (tx_part + FRAME - 1). Uses r0-r5.
tx_frame:
        movw rr0, #tx_part
        call fsum
        mov tx_part + FRAME - 1, r2
        movw rr4, #tx_part
.s:     mov r0, (rr4)+
        call tx_put
        cmpw rr4, #tx_part + FRAME
        br nz, .s
        ret

; This console's frame for step r6, its events from my_in. Uses r0-r5.
ev_out: mov r0, #TAG_EV
        mov tx_part, r0
        mov tx_part + 1, r6
        clr r4                  ; rr4 = 3 * (r6 % RING)
        mov r5, r6
        and r5, #RING - 1
        mult rr4, #3
        mov r0, my_in(rr4)
        mov tx_part + 2, r0
        mov r0, my_in + 1(rr4)
        mov tx_part + 3, r0
        mov r0, my_in + 2(rr4)
        mov tx_part + 4, r0
        jmp tx_frame

; The other's frame for step their_n asked for again (a NAK), unless asked within the last
; NAK_EVERY ticks. Uses r0-r5.
nak:    mov r0, nak_t
        cmp r0, #0
        br nz, .done
        mov r0, #NAK_EVERY
        mov nak_t, r0
        mov r0, naks
        inc r0
        mov naks, r0
        mov r0, #TAG_NAK
        mov tx_part, r0
        mov r0, their_n
        mov tx_part + 1, r0
        clr r0
        mov tx_part + 2, r0
        mov tx_part + 3, r0
        mov tx_part + 4, r0
        jmp tx_frame
.done:  ret

; The other's NAK (rx_part): this console's frames again, from its step to my_n; none if
; none sent from it yet; one no longer kept (RING steps back): the link has failed. Uses
; r0-r7.
resend: mov r6, rx_part + 1
        mov r7, my_n
        sub r7, r6
        br z, .done
        cmp r7, #RING + 1
        br c, .send
        mov r0, rx_err
        inc r0
        mov rx_err, r0
        ret
.send:  mov r0, resent
        add r0, r7
        mov resent, r0
.f:     call ev_out
        inc r6
        dbnz r7, .f
.done:  ret

; This console's events for step my_n: the buttons held now, what the last frame shows
; (`events`), Menu; kept, and sent. Uses r0-r9.
send_events:
        call events
        clr r2                  ; the buttons now
        mov r3, ticks
        and r3, #PAD_RING - 1
        mov r0, pads(rr2)
        mov ev_pad, r0
        mov r0, ev_shot         ; the shot: 0-7, or SHOT_NONE
        cmp r0, #$FF
        br nz, .menu
        mov r0, #SHOT_NONE
.menu:  mov r1, quit
        cmp r1, #0
        br z, .keep
        or r0, #1 << EV_QUIT
        clr r1
        mov quit, r1
.keep:  mov ev_shot, r0
        clr r4                  ; rr4 = 3 * (my_n % RING)
        mov r5, my_n
        and r5, #RING - 1
        mult rr4, #3
        mov r0, ev_pad
        mov my_in(rr4), r0
        mov r0, ev_wake
        mov my_in + 1(rr4), r0
        mov r0, ev_shot
        mov my_in + 2(rr4), r0
        mov r6, my_n            ; and its frame
        call ev_out
        mov r0, my_n
        inc r0
        mov my_n, r0
        ret

; One step for both players: player 1 then player 2 in each phase, the world's between.
; Uses r0-r9.
coop_step:
        pushw rr10
        clr r10                 ; rr10 = 3 * (step % RING)
        mov r0, step
        mov r11, r0
        and r11, #RING - 1
        mult rr10, #3
        mov r0, my_in + 2(rr10) ; Menu on either: both to the title
        mov r1, their_in + 2(rr10)
        or r0, r1
        bbc r0, #EV_QUIT, .go
        popw rr10
        call link_close
        jmp to_title
.go:    mov r0, my_in + 1(rr10) ; the monsters either sees
        mov r1, their_in + 1(rr10)
        or r0, r1
        mov wake_all, r0
        mov r0, step
        mov tick_now, r0
        mov r0, role            ; player 1 in the usual place
        cmp r0, #0
        br z, .mode
        call trade
.mode:  mov r0, mode            ; a card or the intermission: its own step
        cmp r0, #0
        jmp nz, .card
        call clock              ; the level's time (src/title.s)
.a:     clr r9                  ; phase A: player 1, then 2
        call player
        call phase_a
        call trade
        mov r9, #1
        call player
        call phase_a
        call trade
        call quiet_off
        call monsters
        clr r9                  ; phase B
        call quiet
        call phase_b
        call trade
        mov r9, #1
        call quiet
        call phase_b
        call trade
        call quiet_off
        call door_ticks
        clr r9                  ; phase C
        call quiet
        call phase_c
        call trade
        mov r9, #1
        call quiet
        call phase_c
        call trade
        call quiet_off
        call checksum           ; (both consoles' must agree: tools/playtest.py)
        mov r0, role            ; this console's player back
        cmp r0, #0
        br z, .done
        call trade
.done:  popw rr10
        mov r0, step
        inc r0
        mov step, r0
        mov r0, next_lvl        ; at the exit: the intermission (or with no CARDS, the next
        cmp r0, #0              ;   level, or the title after the last)
        br z, .snd
        clr r0
        mov next_lvl, r0
        .if CARDS
        mov r0, #SFX_EXIT       ; (heard on both: the player at the exit may be the other)
        call play_sfx
        mov r0, #5
        mov mode, r0
        .else
        call coop_next
        .endif
.snd:   jmp sound_tick
.card:  clr r9                  ; the card or the intermission: each player's buttons pressed,
        call player             ;   either's
        mov r0, pad_new
        mov ev_pad, r0
        call trade
        mov r9, #1
        call player
        mov r0, pad_new
        mov r1, ev_pad
        or r0, r1
        mov ev_pad, r0
        call trade
        call quiet_off
        call checksum
        mov r0, role            ; this console's player back
        cmp r0, #0
        br z, .go_on
        call trade
.go_on: popw rr10
        mov r0, step
        inc r0
        mov step, r0
        mov r0, ev_pad
        call card_go            ; (src/title.s)
        jmp sound_tick

; The game both consoles share, as it stands after a step (player 1 in the usual place),
; summed into sums[step % RING]: each byte of the ranges `sum_list` lists, after a rotate.
; Play tests compare the two consoles' (tools/playtest.py). Uses r0-r7.
checksum:
        movw rr4, #sum_list
        clr r6
.range: mov r0, (rr4)+          ; a range: its address and length (0: the end)
        mov r1, (rr4)+
        mov r7, (rr4)+
        cmp r7, #0
        br z, .done
.byte:  rl r6
        mov r2, (rr0)+
        add r6, r2
        dbnz r7, .byte
        br .range
.done:  clr r2
        mov r3, step
        and r3, #RING - 1
        mov sums(rr2), r6
        ret

sum_list:
        .dw px                  ; player 1: x, y, angle
        .db 5
        .dw hp                  ; and health, then the kills, rounds, keys and locks
        .db 5
        .dw other               ; player 2: as swap_list, x .. blocked
        .db 10
        .dw spx                 ; the map's monsters (not the slot after: the other player
        .db 2 * MAX_MONSTERS    ;   as each console draws it)
        .dw spy
        .db 2 * MAX_MONSTERS
        .dw stype
        .db MAX_MONSTERS
        .dw mhp                 ; the monsters' health and timers, the things taken
        .db 2 * MAX_MONSTERS + MAX_THINGS / 8
        .dw ndoors              ; the doors
        .db 1 + 3 * MAX_DOORS
        .dw mode                ; the mode and the level
        .db 2
        .dw 0
        .db 0
        .if (mtime != mhp + MAX_MONSTERS) | (taken != mtime + MAX_MONSTERS) | (locks != hp + 4)
        .error "sum_list: its ranges aren't as ram.s lays them out"
        .endif
        .if level != mode + 1
        .error "sum_list: its ranges aren't as ram.s lays them out"
        .endif
        .if dwait != ndoors + 1 + 2 * MAX_DOORS
        .error "sum_list: its ranges aren't as ram.s lays them out"
        .endif

; Player r9 (0: 1, 1: 2) in the usual place gets its events for the step (rr10): its
; buttons (held, and pressed since its last step's), its shot. Effects quiet unless it is
; this console's player. Uses r0-r3.
player: call quiet
        mov r0, role            ; this console's events, or the other's
        cmp r0, r9
        br nz, .theirs
        mov r0, my_in(rr10)
        mov r2, my_in + 2(rr10)
        br .set
.theirs:
        mov r0, their_in(rr10)
        mov r2, their_in + 2(rr10)
.set:   mov r1, pad
        com r1
        and r1, r0
        mov pad_new, r1
        mov pad, r0
        and r2, #$0F
        cmp r2, #SHOT_NONE
        br nz, .shot
        mov r2, #$FF
.shot:  mov ev_shot, r2
        ret

; Effects off while player r9 isn't this console's. Uses r0.
quiet:  mov r0, role            ; (both 0 or 1)
        xor r0, r9
        mov sfx_quiet, r0
        ret

quiet_off:
        clr r0
        mov sfx_quiet, r0
        ret

; Both at the exit's step's end (with CARDS, A on the intermission): the next level, both at
; its start; after the last, the title (co-op over). Uses r0-r9.
coop_next:
        mov r0, level
        inc r0
        cmp r0, #LEVEL_N
        br nc, .end
        mov level, r0
        .if CARDS == 0          ; (with CARDS, heard as the intermission began)
        mov r0, #SFX_EXIT
        call play_sfx
        .endif
        call play_level
        call trade
        call respawn
        jmp trade
.end:   call link_close
        clr r0
        mov level, r0
        jmp to_title

; The view in co-op: the other player as a monster after the map's (its type PLAYER_TYPE),
; placed each frame; `coop_unplace` takes it off again for the game's own count. Uses r0-r3.
coop_place:
        mov r0, coop
        cmp r0, #0
        br z, .no
        clr r2
        mov r3, nmon
        mov r0, #PLAYER_TYPE
        mov stype(rr2), r0
        sll r3
        movw rr0, OTHER_PX
        movw spx(rr2), rr0
        movw rr0, OTHER_PY
        movw spy(rr2), rr0
        mov r0, nmon
        inc r0
        mov nmon, r0
        mov r0, #1              ; place it again
        mov spr_moved, r0
.no:    ret

coop_unplace:
        mov r0, coop
        cmp r0, #0
        br z, .no
        mov r0, nmon
        dec r0
        mov nmon, r0
        clr r2                  ; and its entry cleared: each console's other player differs,
        mov r3, r0              ;   and the game's state (`checksum`) mustn't
        clr r0
        mov stype(rr2), r0
        sll r3
        movw rr0, #0
        movw spx(rr2), rr0
        movw spy(rr2), rr0
.no:    ret

; A on the title's 2 PLAYERS row: with EXTRA RAM on, link (mode 3); off, it rattles. Uses
; r0-r7.
link_start:
        mov r0, xram
        cmp r0, #0
        br nz, .on
        mov r0, #SFX_LOCKED
        jmp play_sfx
.on:    call link_open
        mov r0, #3
        mov mode, r0
        mov r0, #SFX_CLICK
        jmp play_sfx

; A player's health run out: in co-op they start again at the level's start, the level going
; on; alone, the level starts again. Uses r0-r7.
dead:   mov r0, coop
        cmp r0, #0
        jmp z, restart
; The player at the level's start (start_x, start_y, start_a), whole, with START_AMMO
; rounds. Uses r0-r1.
respawn:
        movw rr0, start_x
        movw px, rr0
        movw rr0, start_y
        movw py, rr0
        mov r0, start_a
        mov pa, r0
        mov r0, #HP_MAX
        mov hp, r0
        mov r0, #START_AMMO
        mov ammo, r0
        ret

; Monster k (rr14; rr12 = 2k), one tick: alone, `monster`; in co-op it goes for the nearer
; player (the larger of the distances on each axis the smaller; player 1 on a tie), whom
; the step puts in the usual place for it; what it does is heard on that player's console.
; Uses r0-r9.
mon_one:
        mov r0, coop
        cmp r0, #0
        jmp z, monster
        movw rr0, spx(rr12)
        movw rr2, spy(rr12)
        movw rr4, OTHER_PY      ; player 2's distance
        movw rr8, rr4
        movw rr4, OTHER_PX
        call cheb
        pushw rr6
        movw rr4, py            ; player 1's
        movw rr8, rr4
        movw rr4, px
        call cheb
        popw rr4
        clr r9
        cmpw rr4, rr6
        br nc, .p
        mov r9, #1
.p:     push r9
        call quiet
        cmp r9, #0
        br z, .go
        call trade
.go:    call monster
        pop r9
        cmp r9, #0
        br z, .off
        call trade
.off:   jmp quiet_off

; rr6 = the larger of |rr4 - rr0| and |rr8 - rr2|. Uses r4-r9.
cheb:   movw rr6, rr4
        subw rr6, rr0
        abs6
        movw rr4, rr6
        movw rr6, rr8
        subw rr6, rr2
        abs6
        cmpw rr6, rr4
        br nc, .r
        movw rr6, rr4
.r:     ret

; Z clear when the other player stands in cell r1 (y * 16 + x), in co-op (a doorway:
; `door_ticks`). Uses r0, r2.
other_in:
        mov r0, coop
        cmp r0, #0
        br z, .r
        mov r0, OTHER_PY
        swap r0
        mov r2, OTHER_PX
        or r0, r2
        cmp r0, r1
        br z, .yes
        cmp r0, r0              ; Z set: not there
.r:     ret
.yes:   mov r0, #1
        cmp r0, #0
        ret

coop_end:
code21_end:
        .if code21_end > $8000
        .error "the code outgrows bank $21"
        .endif
        .bank $20               ; the code's bank again, where it left off (src/xram.s)
        .org code20_end
