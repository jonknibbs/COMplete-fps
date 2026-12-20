; RAM. Extended RAM F400-F7FF is the game's (E000-F3FF and F800- are the BIOS's). Labels
; here only name addresses: nothing is emitted. Tests read these by label (tools/peek.py,
; `ram = [...]` in tests/scenarios), so the status block comes first and stays put.

MON_SLOTS = MAX_MONSTERS + 1    ; monsters where they stand: the map's, and in co-op the other
                                ;   player while drawing (src/coop.s); health and timers only
                                ;   the map's
        .org $F400
ram_start:
; --- the status block: what the tests read
draws:       .ds 2              ; frames drawn and shown (word): ticks / draws = frame time
ticks:       .ds 1              ; counted by the Timer1 handler, 60 a second
done_ticks:  .ds 1              ; ticks the main loop has run the logic for
px:          .ds 2              ; the player: x, y in 8.8 fixed point (cell . fraction),
py:          .ds 2              ;   big-endian like every word
pa:          .ds 1              ;   and the angle, 256ths of a turn: 0 east, 64 south
heights:     .ds RAYS           ; the last cast, by ray: half-height (bits 0-6, 1-127), bit
                                ;   7 set for a y-side (east-west face, the dark shade)
texcols:     .ds RAYS           ;   and the texel column hit (bits 0-2) and the wall's type
                                ;   less 1 (bits 3-6)
nmon:        .ds 1              ; the map's monsters (src/monsters.s)
sproj:       .ds 4 * VIEW_SLOTS ; the view's slots (src/sprites.s), the nearest things and
                                ;   monsters seen, for the pose: its half-height (0: none),
                                ;   first ray, the ray after its last, its first ray's place
                                ;   in it,
sart:        .ds VIEW_SLOTS     ;   and its art (sprite type)
sorder:      .ds VIEW_SLOTS     ; the slots far to near: the order they are drawn in
mslot:       .ds MON_SLOTS      ; by monster, its view slot ($FF: not on the view)
hud_dir:     .ds 1              ; the HUD (src/hud.s): the heading (0 east .. 6 north, 7 NE),
hud_door:    .ds 1              ;   1 when it prompts "A:OPEN", 2 "LOCKED",
hud_cell:    .ds 1              ;   and the player's cell on its map (y * 16 + x)

; --- the loop
back_page:   .ds 1              ; the VRAM page being drawn (0 or 1); the other is shown
pad:         .ds 1              ; buttons held (1 = pressed)
pad_new:     .ds 1              ; pressed since the last tick
tick_now:    .ds 1              ; the tick the logic is running
pads:        .ds PAD_RING       ; the buttons at each tick, by tick % PAD_RING (tick_irq)

; --- the cast (src/cast.s), set up each frame
cast_x:      .ds 2              ; the pose of the last cast (cast_x $FFFF: none yet)
cast_y:      .ds 2
cast_a:      .ds 1

; --- the sprites' projection (src/sprites.s)
sdepth:      .ds 2 * VIEW_SLOTS ; depth by slot (8.8; 0 when none), for the sort

; --- the doors (src/doors.s), by door
ndoors:      .ds 1              ; the map's doors
dopen:       .ds MAX_DOORS      ; how far open: 0 shut, $FF open (passable), in 1/256 cells
dmove:       .ds MAX_DOORS      ; 0 still, 1 opening, 2 open (waiting), 3 closing
dwait:       .ds MAX_DOORS      ; ticks left open

dframe:      .ds 1              ; frames drawn, mod 256: `fresh` marks
fresh:       .ds RAYS           ; dframe where draw redrew the ray's column this frame

; --- the drawing (src/view.s): what each VRAM page holds, by ray: `heights` bytes, then
; `texcols` bytes ($FF there: not known, draw the whole column)
drawn0:      .ds 2 * RAYS
drawn1:      .ds 2 * RAYS
sdrawn:      .ds 5 * VIEW_SLOTS ; by slot, its `sproj` and `sart` as last drawn (either page)
; --- sound (src/sound.s)
sfx:         .ds 1              ; the effect playing (SFX_*), 0: none
sfx_req:     .ds 1              ; the highest asked for this tick, 0: none
sfx_note:    .ds 1              ; its next note (an offset in sfx_notes)
sfx_t:       .ds 1              ; ticks left of the note playing
sfx_mute:    .ds 1              ; bit 0: muted (the Sound button)
sfx_played:  .ds 1              ; effects started (mod 256): what tests count
stride:      .ds 1              ; ticks walked, for footsteps
blocked:     .ds 1              ; 1: walking, and stopped (bumped)
mus_pos:     .ds 2              ; the music (src/music.s): its next note (offset in `music`),
mus_t:       .ds 1              ;   ticks left of the one playing,
mus_loops:   .ds 1              ;   and times round (mod 256)
mus_on:      .ds 1              ;   1: it plays (MUSIC_ON)

; --- the monsters where they stand (src/monsters.s), by monster
spx:         .ds 2 * MON_SLOTS  ; x, y (8.8)
spy:         .ds 2 * MON_SLOTS
stype:       .ds MON_SLOTS      ; its art (sprite type)
mhp:         .ds MAX_MONSTERS   ; its health (bits 0-6; 0: dead), bit 7 set once awake
mtime:       .ds MAX_MONSTERS   ; ticks to its next blow
taken:       .ds MAX_THINGS / 8 ; the map's things taken (pickups): bit n % 8 of byte n / 8
spr_moved:   .ds 1              ; 1: a monster moved or changed, a thing was taken: place them
                                ;   again (`project`)
hp:          .ds 1              ; the player's health, 0-HP_MAX
kills:       .ds 1              ; monsters killed (mod 256)
ammo:        .ds 1              ; the player's rounds, 0-AMMO_MAX
keys:        .ds 1              ; keys the player holds (each opens every locked door)
locks:       .ds 1              ; the doors still locked: bit n, door n (MAP_LOCKS at the start)
fps_on:      .ds 1              ; 1: the HUD shows the frame rate, in the heading's place (C)
fps:         .ds 1              ; frames drawn in the last whole second of Timer1 ticks,
fps_t:       .ds 1              ;   which ended at tick fps_t,
fps_d:       .ds 1              ;   when draws' low byte was fps_d
gun:         .ds 1              ; ticks the gun's firing frame shows yet (GUN_FLASH a shot)
gun_pg:      .ds 2              ; the gun's frame each VRAM page holds (0 held, 1 firing)

mode:        .ds 1              ; 0: playing; 1: the title screen, choosing a level (src/title.s);
                                ;   2: a notice before EXTRA RAM turns on (src/xram.s); 3: 2
                                ;   PLAYERS, linking (src/coop.s); 4: a level's card, before it
                                ;   starts; 5: the intermission after its exit (src/title.s)
level:       .ds 1              ; the level played, or chosen on the title (an index in `levels`)
quit:        .ds 1              ; not 0: Menu was pressed (tick_irq): back to the title
start_x:     .ds 2              ; where the level starts the player (restart): x, y (8.8)
start_y:     .ds 2
start_a:     .ds 1              ;   and angle
coop:        .ds 1              ; 1: two players, linked (src/coop.s; their state is EXTRA RAM's)
xram:        .ds 1              ; 1: EXTRA RAM on (XRAM_START up to the store's signature: src/xram.s)
notice:      .ds 1              ; mode 2's notice: 0 turning it on, 1 erasing the Phone Book first
power:       .ds 1              ; not 0: Power was pressed (tick_irq)
bios_t1:     .ds 2              ; the BIOS's Timer1 vector, put back by power_off
bios_t1_bank: .ds 1             ;   and its bank
card_t:      .ds 1              ; ticks left of a level's card (co-op: steps)
ltime:       .ds 2              ; the level's time (`clock`, src/title.s): seconds, at most 99:59,
ltime_t:     .ds 1              ;   and ticks into the next

; --- scratch, overlaid: the render's cast (src/cast.s) and its sprites' projection
; (src/sprites.s, run after the cast), and the logic tick's (walking, the monsters), never
; at once: the tick and the frame take turns in the main loop, and nothing is kept between
; one cast or tick and the next
scratch:
pa16:        .ds 2              ; pa * 16: the view's centre in 4096ths of a turn (2 * 2048ths)
fx:          .ds 1              ; x's fraction, and 256 minus it (0 meaning 256)
fxn:         .ds 1
fy:          .ds 1              ; the same for y
fyn:         .ds 1
pidx:        .ds 1              ; the player's cell, y * 16 + x
hit_cell:    .ds 1              ; the ray just cast: the cell it hit, and the place across the
hit_f:       .ds 1              ;   face (0-255, read left to right; `texel`)
prev_cell:   .ds 1              ; the same for the even ray before it (`store`)
prev_f:      .ds 1
sv4:         .ds 2              ; the cast's walk, kept while a ray hits a door it may
                                ;   pass: sideX (y hits) or sideY (x hits), deltaX, deltaY
sv10:        .ds 2
sv12:        .ds 2
svd:         .ds 2              ;   and the distance where it entered the door's cell
scratch_cast:
        .org scratch
cmag:        .ds 1              ; |cos pa|, |sin pa| (0.8)
smag:        .ds 1
dsg:         .ds 1              ; the signs of depth's terms for this quadrant (bit 0: x's,
lsg:         .ds 1              ;   bit 1: y's), and of lateral's
sgn:         .ds 1              ; the sprite's offset: bit 0 x negative, bit 1 y negative
sdx:         .ds 2              ;   and its size on each axis (8.8)
sdy:         .ds 2
acc:         .ds 2              ; a sum's first term
latm:        .ds 2              ; |lateral| (8.8), and its sign (bit 7)
lneg:        .ds 1
shh:         .ds 1              ; the half-height
cdepth:      .ds 2              ; the sprite being placed: its depth (8.8),
cart:        .ds 1              ;   its art,
cmon:        .ds 1              ;   its monster ($FF: a thing)
vfill:       .ds 1              ; the view's slots filled so far
far_s:       .ds 1              ; all filled: the farthest (the first of equal depths),
far_d:       .ds 2              ;   and its depth
scratch_project:
        .org scratch
mstep:       .ds 1              ; 1: the monster being moved has moved this tick
mstep_n:     .ds 1              ;   and its kind's step (step_of)
ox:          .ds 2              ; the position before this tick's walk
oy:          .ds 2
ev_pad:      .ds 1              ; the player's events for the tick (`events`): its buttons,
ev_wake:     .ds 1              ;   the monsters it sees (bit k, monster k),
ev_shot:     .ds 1              ;   and the monster B would hit ($FF: none)
wake_all:    .ds 1              ; the monsters any player sees
due:         .ds 1              ; the main loop's ticks left to run this frame (live between
                                ;   ticks, never while drawing)
scratch_tick:
        .org scratch
sp_bank:     .ds 1              ; the sprite being drawn (`sprites`): its strips' image bank,
sp_line:     .ds 1              ;   line, row,
sp_row:      .ds 1
sp_top:      .ds 1              ;   and the screen rows it covers: the first, how many
sp_n:        .ds 1
scratch_draw:
        .if scratch_draw > scratch_project
        .error "scratch: the projection's part must be the largest"
        .endif
        .if scratch_tick > scratch_project
        .error "scratch: the projection's part must be the largest"
        .endif
        .if scratch_cast > scratch_project
        .error "scratch: the projection's part must be the largest"
        .endif
        .org scratch_project

hud0:        .ds 6              ; and the HUD's hud_dir, hud_door, hud_cell, hp, ammo, keys
hud1:        .ds 6              ;   ($FF: not drawn)
ram_end:
        .if ram_end > $F800
        .error "out of the game's RAM (F400-F7FF)"
        .endif

; --- EXTRA RAM (src/xram.s), XRAM_START up to the store's signature: co-op's (src/coop.s),
; only while EXTRA RAM is on (cleared when the link opens, and when EXTRA RAM goes off)
OTHER_N = 16                    ; the other player's state: `swap_list`'s bytes
RING = 8                        ; steps' events kept (a power of 2, more than DELAY + 1)
RX_N = 64                       ; bytes the UART's interrupt keeps until the loop takes them
TX_N = 64                       ;   and bytes waiting to be sent (powers of 2; a resend's 8
                                ;   frames at most)
        .org XRAM_START
other:       .ds OTHER_N        ; the other player, as `swap_list` lists the place's bytes:
                                ;   x, y, angle, health, rounds, ... (src/coop.s)
role:        .ds 1              ; 0: this console's player goes first in each step; 1: second
nonce:       .ds 1              ; this console's number, sent while linking: the higher first
link_st:     .ds 1              ; 0 shut; 1 seeking (HELLO sent); 2 READY sent; 3 linked
hello_t:     .ds 1              ;   ticks to the next HELLO
hs_tag:      .ds 1              ;   the handshake's tag just received (0: none yet)
got_ready:   .ds 1              ;   1: the other's READY came
step:        .ds 1              ; the step co-op runs next (mod 256; `tick_now` while it runs)
my_n:        .ds 1              ; steps this console's events are known for (sent)
their_n:     .ds 1              ;   and the other's (received)
stall_t:     .ds 1              ; ticks waiting for the other's events (LINK_LOST: lost)
next_lvl:    .ds 1              ; 1: a player was at the exit: the next level after the step
sums:        .ds RING           ; each step's checksum, by step % RING (src/coop.s: play tests)
sfx_quiet:   .ds 1              ; 1: the step is running the other player's part: its effects
                                ;   aren't heard here (play_sfx)
my_in:       .ds 3 * RING       ; this console's events by step % RING: buttons, monsters
their_in:    .ds 3 * RING       ;   seen, the shot (bits 0-3, 8: none; bit 7: Menu); the other's
rx_part:     .ds FRAME          ; the other's frame coming in (src/coop.s: tag, step, events,
rx_got:      .ds 1              ;   check), bytes of it so far
tx_part:     .ds FRAME          ; this console's going out
rx_err:      .ds 1              ; a step asked for no longer kept: the link has failed
rx_bad:      .ds 1              ; bytes slid past (not a frame) and the UART's errors, counted
nak_t:       .ds 1              ; ticks till a NAK may be sent again
naks:        .ds 1              ; NAKs sent, counted
resent:      .ds 1              ; frames sent again, counted
rx_buf:      .ds RX_N           ; bytes in (`link_irq`, the UART's interrupt)
rx_head:     .ds 1              ;   the next the interrupt fills
rx_tail:     .ds 1              ;   the next the loop takes
tx_buf:      .ds TX_N           ; bytes out
tx_head:     .ds 1
tx_tail:     .ds 1
uart_vec:    .ds 2              ; the BIOS's UART vector and bank, put back when the link shuts
uart_bank:   .ds 1
xram_end:
        .if xram_end > STORE_SIG
        .error "out of EXTRA RAM"
        .endif
