; The view: one tick of logic (`update`), one frame of drawing (`render`), and the column
; renderer every ray caster ends in (`draw_column`).
;
; Milestone 0 has no map and no rays yet: `render` gives each column a made-up wall height
; (a triangle wave that the D-pad scrolls) so draw_column can be seen and timed.

CEILING = $00                   ; four pixels of pen 0
FLOOR = $55                     ; pen 1
WALL_LIGHT = $AA                ; pen 2
WALL_DARK = $FF                 ; pen 3
HORIZON = SCREEN_H / 2          ; the row walls are centred on (a multiple of 4)
MAX_HALF = HORIZON              ; the tallest half-wall: the whole column
SCROLL_SPEED = 2                ; test scene: columns a tick

; ----------------------------------------------------------------- one tick of logic
update: call read_input
        mov r0, pad
        bbc r0, #PAD_LEFT, .right
        mov r1, phase
        sub r1, #SCROLL_SPEED
        mov phase, r1
.right: bbc r0, #PAD_RIGHT, .done
        mov r1, phase
        add r1, #SCROLL_SPEED
        mov phase, r1
.done:  ret

; ----------------------------------------------------------------- one frame
; The test scene: column x's wall has half-height 8 + tri((x + phase) % 128), tri(t) being
; t for t < 64 and 127 - t after; bit 6 of x + phase picks its shade.
render: clr r10                 ; x
.col:   mov r0, phase
        add r0, r10
        mov r1, r0
        and r1, #127
        cmp r1, #64
        br c, .up               ; t < 64
        mov r2, #127
        sub r2, r1
        mov r1, r2
.up:    add r1, #8
        mov r5, r1
        mov r6, #WALL_DARK
        bbs r0, #6, .shade
        mov r6, #WALL_LIGHT
.shade: mov r4, r10
        call draw_column
        inc r10
        cmp r10, #SCREEN_W
        br nz, .col
        ret

; ----------------------------------------------------------------- the column renderer
; Draw screen column r4 (0-199) on the back page: ceiling, a wall of half-height r5 (0-80,
; clamped) centred on HORIZON in the 4-pixel pattern r6, then floor. All 40 bytes of the
; column are written, top to bottom, so nothing needs clearing first.
;
; With hh = q * 4 + a, the wall covers 2q whole bytes, and when a > 0 one partial byte at
; each end, which the masks below build: rows 4-a..3 of the top byte and 0..a-1 of the
; bottom one are wall.
draw_column:
        cmp r5, #MAX_HALF + 1
        br c, .h
        mov r5, #MAX_HALF
.h:     clr r2
        mov r3, r4
        mult rr2, #COLUMN       ; rr2 = x * 40
        addw rr2, #VRAM0
        mov r0, back_page
        cmp r0, #0
        br z, .p0
        addw rr2, #PAGE1
.p0:    mov r4, r5
        srl r4
        srl r4                  ; q
        mov r1, #HORIZON / 4
        sub r1, r4              ; ceiling bytes (and floor bytes) with no partial ends
        sll r4                  ; 2q: whole wall bytes
        clr r8
        mov r9, r5
        and r9, #3              ; rr8 = a
        br z, .ceil
        dec r1                  ; a partial byte at each end
.ceil:  mov r7, r1
        mov r0, #CEILING
        call fill
        cmp r9, #0
        br z, .wall
        mov r0, top_mask(rr8)   ; the top partial byte: ceiling above, wall below
        and r0, r6
        mov (rr2)+, r0
.wall:  mov r7, r4
        mov r0, r6
        call fill
        cmp r9, #0
        br z, .floor
        mov r0, bottom_mask(rr8) ; the bottom partial byte: wall above, floor below
        mov r7, r0
        com r7
        and r7, r6
        and r0, #FLOOR
        or r0, r7
        mov (rr2)+, r0
.floor: mov r7, r1
        mov r0, #FLOOR
        ; and on into fill

; Write byte r0 r7 times at rr2, moving rr2 on. r7 may be 0.
fill:   cmp r7, #0
        br z, .done
.f:     mov (rr2)+, r0
        dbnz r7, .f
.done:  ret

; Masks by a = hh % 4 (a = 0 is never read): the rows that are wall in the top partial
; byte, and the rows that are floor in the bottom one.
top_mask:    .db $00, $03, $0F, $3F
bottom_mask: .db $00, $3F, $0F, $03
