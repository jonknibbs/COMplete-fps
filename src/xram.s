; EXTRA RAM: the top of the BIOS's battery-backed store, XRAM_START up to its signature,
; taken for co-op when the player turns it on (the title's EXTRA RAM row). The store is a
; chain from STORE of entries ($F0, a length, length bytes, the length again) ending in $FF:
; the Phone Book's (docs/extended-ram.md). Turning it on walks the chain first: when it ends
; below XRAM_START a notice says what it means (NOTICE_INFO), and A turns it on; when it
; reaches further (or isn't as expected) the notice says the Phone Book is in the way
; (NOTICE_ERASE), and A erases it first. B keeps things as they were. Turning it off, and
; Power, clear the game's part, so nothing of the game's stays past the chain.
;
; `xram` is 1 while it is on (the game's RAM only: off at every start); `mode` 2 shows the
; notice, `notice` which one (0 info, 1 erase).
;
; This file, src/title.s and src/coop.s are in the tables' bank ($21, always mapped at MMU3),
; after them: the code's bank is full. src/coop.s goes back to the code's bank at its end.
code20_end:
        .bank $21
        .org tables_end

; A on the title's EXTRA RAM row: off clears it; on shows the notice. Uses r0-r7.
xram_toggle:
        mov r0, xram
        cmp r0, #0
        br z, .on
        call xram_clear
        clr r0
        mov xram, r0
        mov r0, #SFX_CLICK
        jmp play_sfx
.on:    call store_end
        clr r2
        cmpw rr0, #XRAM_START   ; the chain's end below the game's part: it fits
        br c, .fits
        inc r2
.fits:  mov notice, r2
        mov r0, #2
        mov mode, r0
        mov r0, #SFX_CLICK
        jmp play_sfx

; Where the store's chain ends: rr0 = its $FF, or $FFFF when it isn't as expected (a tag
; not $F0, or past the signature). Uses r0-r3.
store_end:
        movw rr0, #STORE
.next:  mov r2, @rr0
        cmp r2, #$FF
        br z, .done
        cmp r2, #$F0
        br nz, .bad
        incw rr0
        mov r3, @rr0            ; its length: the entry is that and 3 bytes
        clr r2
        addw rr0, rr2
        addw rr0, #2
        cmpw rr0, #STORE_SIG
        br c, .next
.bad:   movw rr0, #$FFFF
.done:  ret

; One tick of the notice: A turns EXTRA RAM on (erasing the Phone Book first, for the
; erase notice); B goes back to the title as it was. Uses r0-r9.
notice_tick:
        call read_input
        clr r0                  ; Menu does nothing here
        mov quit, r0
        mov r0, pad_new
        bbs r0, #PAD_A, .yes
        bbc r0, #PAD_B, .snd
        mov r0, #1              ; B: back
        mov mode, r0
        mov r0, #SFX_CLICK
        call play_sfx
        br .snd
.yes:   mov r0, notice
        cmp r0, #0
        br z, .on
        call store_erase
.on:    mov r0, #1
        mov xram, r0
        mov mode, r0
        mov r0, #SFX_PICKUP
        call play_sfx
.snd:   jmp sound_tick

; Draw the notice on the back page. Uses r0-r7.
notice_draw:
        mov DMBR, #NOTICE_INFO
        mov r0, notice
        cmp r0, #0
        br z, .img
        mov DMBR, #NOTICE_ERASE
.img:   clr r2                  ; the screen: lines 0-199, rows 0-159
        clr r3
        mov r4, #SCREEN_W - 1
        mov r5, #SCREEN_H - 1
        clr r6
        clr r7
        jmp image

; The game's part of the store to zeros. Uses r0-r2.
xram_clear:
        movw rr0, #XRAM_START
        clr r2
.c:     mov (rr0)+, r2
        cmpw rr0, #STORE_SIG
        br nz, .c
        ret

; Erase the Phone Book: the store empty ($F0 0 0 $FF), the rest of it zeros, its signature
; as it was. Uses r0-r3.
store_erase:
        movw rr0, #STORE
        mov r2, #$F0
        mov (rr0)+, r2
        clr r2
        mov (rr0)+, r2
        mov (rr0)+, r2
        mov r3, #$FF
        mov (rr0)+, r3
.z:     mov (rr0)+, r2
        cmpw rr0, #STORE_SIG
        br nz, .z
        ret

; Power (tick_irq set `power`): EXTRA RAM's part cleared and off, then the console off.
; Under the open BIOS, which has no power-off, the game goes on. Uses r0-r3.
power_down:
        clr r0
        mov power, r0
        mov r0, xram
        cmp r0, #0
        br z, power_off
        call link_close         ; the link shut first (src/coop.s)
        call xram_clear
        clr r0
        mov xram, r0

; The console's BIOS's own power-off, kernel BIOS_POWER_OFF at MMU1 (where its shell goes
; for the Power key): sound and interrupts off, the LCD off, `stop` until Power is pressed
; again, then the BIOS starts again with battery RAM as it was. Its Timer1 vector and bank
; go back first, as it had them at launch. The open BIOS has no power-off: if the bytes there
; aren't the console's BIOS's, nothing happens. (As Ants vs Marbles does.) Uses r0-r2.
power_off:
        call console_bios
        br nz, .no
        di
        movw rr0, bios_t1
        movw TIMER1_VECTOR, rr0
        mov r0, bios_t1_bank
        mov TIMER1_BANK, r0
        jmp BIOS_POWER_OFF
.no:    ret

; Z set when the BIOS is the console's: its power-off's first bytes at BIOS_POWER_OFF
; (`clr r0`, then `mov $0169, r0`), which the open BIOS hasn't. Uses r0-r2.
console_bios:
        movw rr0, #BIOS_POWER_OFF
        mov r2, (rr0)+
        or r2, (rr0)+
        br nz, .no
        mov r2, (rr0)+
        cmp r2, #$39
        br nz, .no
        mov r2, @rr0
        cmp r2, #$80
.no:    ret

; Test carts only: the store as a console's BIOS leaves it (empty, signed; the open BIOS
; leaves battery RAM zeros), then STORE_FILL entries in it, each 243 bytes, so 20 end below
; XRAM_START and 21 reach into it, or with bit 7 set a chain broken (an entry tagged $E0,
; then the chain's $FF); and with STORE_JUNK, $5A over the game's part, as if left there. Uses r0-r4.
        .if STORE_FILL | STORE_JUNK
store_test:
        movw rr0, #STORE_SIG
        mov r2, #$AA
        mov (rr0)+, r2
        mov (rr0)+, r2
        mov (rr0)+, r2
        mov @rr0, r2
        call store_erase
        movw rr0, #STORE + 3
        .if STORE_FILL & $80
        mov r2, #$E0            ; an entry tagged $E0, not $F0, of length 0; then $FF
        mov (rr0)+, r2
        clr r2
        mov (rr0)+, r2
        mov (rr0)+, r2
        mov r2, #$FF
        mov @rr0, r2
        .endif
        .if STORE_FILL & $7F
        mov r4, #STORE_FILL
.entry: mov r2, #$F0
        mov (rr0)+, r2
        mov (rr0)+, r2          ; its length, $F0
        mov r3, #$F0
        mov r2, #$41
.body:  mov (rr0)+, r2
        dec r3
        br nz, .body
        mov r2, #$F0
        mov (rr0)+, r2
        dec r4
        br nz, .entry
        mov r2, #$FF
        mov @rr0, r2
        .endif
        .if STORE_JUNK
        movw rr0, #XRAM_START
        mov r2, #$5A
.j:     mov (rr0)+, r2
        cmpw rr0, #STORE_SIG
        br nz, .j
        .endif
        ret
        .endif
