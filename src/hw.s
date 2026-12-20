; The machine: screen, timing, input and BIOS constants. See the studio's docs/assembly.md.

; --- the screen: 200x160, 4 pens (0 lightest, 3 darkest). VRAM is column-major: a column
; is 40 bytes, a byte holds 4 vertical pixels, the top one in bits 7-6.
SCREEN_W = 200
SCREEN_H = 160
VRAM0 = $A000                   ; VRAM page 0 (write-only); page 1 is $2000 higher
VRAM_END = $E000
PAGE1 = $2000                   ; VRAM page 1 - page 0
COLUMN = 40                     ; VRAM bytes in a screen column

; --- the DMA blitter (see view.s, `copy`)
DMC_OPAQUE = $83                ; DMC: image bank to VRAM, every pen copied
DMC_CLEAR = $82                 ;   or every pen but 0 (see-through)
PEN_LIGHT = $E4                 ; DMPL: pens as they are
PEN_DARK = $F8                  ;   or each one darker (3 stays 3) but 0 (the ceiling's):
                                ;   a wall's y-side
PEN_GUN = $E0                   ;   or the gun's: pen 1 white (pen 0 is see-through)

; --- timing: Timer1 ticks 60 times a second
TICK_SELECT = $81               ; TM1C: Timer1 on, prescaler selection 1
TICK_LIMIT = 81                 ; TM1D: 60.3 Hz in the emulator's clock model
MAX_CATCH_UP = 4                ; logic ticks run per frame at most
PAD_RING = 8                    ; ticks of button samples kept (a power of 2, > MAX_CATCH_UP)
IE0_RUN = $00                   ; LCDC (vblank) and DMA requests are polled, not taken
IE0_DMA = $80                   ; IE0 while a DMA runs: only its request wakes the halt
IE0_UART = $08                  ; IE0: the UART's interrupt, while linked (src/coop.s)
IE1_RUN = $50                   ; Timer1 (our tick) and the clock timer (the BIOS's clock)

; --- input bits in `pad` (U D L R B Pause Sound A: B in Menu's place, which the game
; doesn't use)
PAD_UP = 0
PAD_DOWN = 1
PAD_LEFT = 2
PAD_RIGHT = 3
PAD_B = 4
PAD_C = 5                       ; (in Pause's place)
PAD_SOUND = 6
PAD_A = 7

; --- the BIOS
IRQ_TAIL = $2142                ; how a Timer1 handler returns (restores MMU2, iret)
TIMER1_VECTOR = $0102           ; the RAM vector the BIOS's Timer1 stub calls through
TIMER1_BANK = $A6               ; and the memory bank it maps at MMU2 first
BIOS_POWER_OFF = $26C5          ; the console's BIOS's power-off, at MMU1 (src/xram.s)
STORE = $E000                   ; the BIOS's battery-backed store (the Phone Book's),
STORE_SIG = $F3FC               ;   and its signature (AA AA AA AA): docs/extended-ram.md
