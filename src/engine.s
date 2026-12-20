; The cart header, boot, the Timer1 tick, the main loop (logic per tick, one draw per frame,
; double buffered), input. The patterns are Starfall's (the studio's examples/asm/starfall).

        .title "COMPL FPS"      ; the name on the BIOS menu (9 characters at most: COMplete FPS)
        .program_id 0           ; no save record (yet)
        .icon ICON_BANK, 0, 0   ; the picture on the BIOS's cart chooser (art/icon.txt)
                                ; (.chip is in tables.s: the strips decide the size)

; The BIOS maps the header's bank ($20) at MMU2, 4000-5FFF, and calls 4020 with a message in
; r2: 0 is run. Return from anything else (3, init, comes at power-on and at launch).
        .bank $20
        .org $4020
entry:  cmp r2, #0
        br z, start
        ret

start:  di
        movw rr4, TIMER1_VECTOR ; the BIOS's, for power_off
        mov r6, TIMER1_BANK
        movw rr0, #tick_irq     ; take over Timer1: the vector, then the handler's bank
        movw TIMER1_VECTOR, rr0
        mov TIMER1_BANK, #bank(tick_irq)
        mov TM1D, #TICK_LIMIT   ; the limit first: writing TM1C restarts the count
        mov TM1C, #TICK_SELECT
        mov IE0, #IE0_RUN
        mov IE1, #IE1_RUN
        movw rr0, #ram_start    ; clear our RAM
        clr r2
.clr:   mov (rr0)+, r2
        cmpw rr0, #ram_end
        br nz, .clr
        movw bios_t1, rr4
        mov bios_t1_bank, r6
        call clear_screen
        mov MMU3, #bank(tables_start)   ; the tables, walk steps and more code at 6000-7FFF
        .if STORE_FILL | STORE_JUNK     ; test carts: the store as the test wants it
        call store_test
        .endif
        call sound_init         ; the BIOS leaves sound as it was (after MMU3: music_wave)
        .if MENU
        mov MMU4, #bank(music)  ; a map's bank: the music is in each (src/music.s)
        call to_title           ; the title screen, the first level chosen
        .else
        mov MMU4, #GAME_BANK    ; the level's map at 8000-9FFF (GAME_MAP)
        mov r0, #LEVEL
        mov level, r0
        movw rr0, #START_X      ; the entry file's pose
        movw start_x, rr0
        movw rr0, #START_Y
        movw start_y, rr0
        mov r0, #START_ANGLE
        mov start_a, r0
        call restart            ; the player, the sprites and the doors (src/monsters.s)
        call forget
        .endif
        bclr LCDC, #6           ; show page 0 and draw on page 1 first
        mov r0, #1
        mov back_page, r0
        ei

; ----------------------------------------------------------------- the main loop
; Run the logic once for every tick since the last frame (at most MAX_CATCH_UP, so a slow
; frame doesn't change the game's speed), draw the back page, wait for vblank, flip.
main:   mov r0, ticks
        mov r1, done_ticks
        mov r2, r0
        sub r2, r1              ; ticks due (8-bit, so it wraps correctly)
        br z, main
        cmp r2, #MAX_CATCH_UP + 1
        br c, .run
        mov r2, #MAX_CATCH_UP   ; too far behind: drop the rest
        mov r1, r0
        sub r1, r2
.run:   mov tick_now, r1        ; the last tick run: update runs the ones after it
        add r1, r2
        mov done_ticks, r1
        mov due, r2
.tick:  call update
        mov r0, due
        dec r0
        mov due, r0
        br nz, .tick
        call render
        call wait_vblank
        mov r0, back_page       ; show the page just drawn, draw on the other
        cmp r0, #0
        br z, .show0
        bset LCDC, #6
        clr r0
        br .flip
.show0: bclr LCDC, #6
        mov r0, #1
.flip:  mov back_page, r0
        movw rr0, draws
        incw rr0
        movw draws, rr0
        br main

; Timer1, through the BIOS's stub, which has switched to register bank $38 (so r0-r3 here
; are not the main loop's) and saved MMU2. It must sit in 4000-5FFF: the stub maps only
; MMU2. It counts the tick and samples the buttons for it into pads[tick % 8], so the
; logic sees each tick's buttons however late the main loop runs it.
tick_irq:
        mov r0, ticks
        inc r0
        mov ticks, r0
        clr r2
        mov r3, r0
        and r3, #PAD_RING - 1
        mov P1, #$FF
        mov P2, #$7F
        mov r0, P0              ; U D L R Menu Pause Sound A
        com r0
        mov r1, P1              ; B, C in bits 0-1
        mov P2, #$FF            ; the select is P1 and P2 together: reading the row left B's
        mov P1, #$FF            ;   and C's lines in P1 (held, they'd keep the row on P0, Up
                                ;   read as Power: tests/scenarios/keys-held.toml); P1 last,
                                ;   or the row, still selected, puts them back
        bbc r0, #PAD_B, .nom    ; Menu (in B's bit until B takes it): back to the title
        mov quit, r0
.nom:   bclr r0, #PAD_B         ; B in Menu's place
        bbs r1, #0, .nob        ; (active low)
        bset r0, #PAD_B
.nob:   bclr r0, #PAD_C         ; C in Pause's
        bbs r1, #1, .noc
        bset r0, #PAD_C
.noc:   bbs P0, #0, .nop        ; Power (P0 bit 0 with P2 $FF, active low): src/xram.s
        mov r1, #1
        mov power, r1
.nop:
        mov pads(rr2), r0
        jmp IRQ_TAIL

; The UART's interrupt (the link cable: src/coop.s): a byte in goes into rx_buf (dropped
; when it is full); the last byte out gone, the next from tx_buf. The two BIOSes' stubs come
; in differently (src/coop.s's link_open installs the one that fits): the console's calls
; it with MMU2 pushed, in the interrupted code's registers, so `link_irq_call` saves r0-r3
; and returns; the emulator's open BIOS jumps to it in register bank $38, as to Timer1's,
; so `link_irq` leaves by its tail.
link_irq_call:
        push r0
        push r1
        push r2
        push r3
        call uart_io
        pop r3
        pop r2
        pop r1
        pop r0
        ret

link_irq:
        call uart_io
        jmp IRQ_TAIL

uart_io:
        clr r2
        bbc URTS, #0, .tx
        mov r0, URTR
        mov r3, rx_head
        mov rx_buf(rr2), r0
        inc r3
        and r3, #RX_N - 1
        mov r1, rx_tail
        cmp r3, r1
        br z, .tx               ; full: dropped
        mov rx_head, r3
.tx:    mov r0, URTS            ; errors (cleared by reading it): a byte lost, counted
        mov r1, r0
        and r1, #$1C
        br z, .send
        mov r1, rx_bad
        inc r1
        mov rx_bad, r1
.send:  bbc r0, #1, .done
        mov r3, tx_tail
        mov r1, tx_head
        cmp r3, r1
        br z, .done
        mov r0, tx_buf(rr2)
        mov URTT, r0
        inc r3
        and r3, #TX_N - 1
        mov tx_tail, r3
.done:  ret

; Neither VRAM page's view nor HUD is known: draw them whole (a sprite's record may be
; stale, which only marks columns not known again). Uses r0-r2.
forget: movw rr0, #drawn0
        mov r2, #$FF
.unk:   mov (rr0)+, r2
        cmpw rr0, #drawn0 + 2 * RAYS
        br nz, .unk
        movw rr0, #drawn1
.unk1:  mov (rr0)+, r2
        cmpw rr0, #drawn1 + 2 * RAYS
        br nz, .unk1
        movw rr0, #hud0         ; nor the HUD
.unk2:  mov (rr0)+, r2
        cmpw rr0, #hud1 + 6
        br nz, .unk2
        ret

; Wait for the LCD's vblank request (IR0 bit 0), or 2 ticks if it never comes.
wait_vblank:
        mov r1, ticks
        add r1, #2
        bclr IR0, #0
.w:     bbs IR0, #0, .done
        mov r0, ticks
        cmp r0, r1
        br nz, .w
.done:  ret

; The next tick's buttons (tick_now + 1, as tick_irq sampled them) into `pad` (held) and
; `pad_new` (pressed since the last tick), 1 = pressed.
read_input:
        mov r0, tick_now
        inc r0
        mov tick_now, r0
        clr r2
        mov r3, r0
        and r3, #PAD_RING - 1
        mov r0, pads(rr2)
        mov r3, pad
        com r3
        and r3, r0
        mov pad_new, r3
        mov pad, r0
        ret

; Both VRAM pages to pen 0.
clear_screen:
        movw rr0, #VRAM0
        clr r2
.c:     mov (rr0)+, r2
        cmpw rr0, #VRAM_END
        br nz, .c
        ret
