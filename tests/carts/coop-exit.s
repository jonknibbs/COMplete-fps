; The release cart, but co-op (2 PLAYERS on the title) starts both players by the first
; level's exit, (14.5, 3.5) facing east (as tests/carts/exit.s), for co-op's play tests of
; going on to the next level (tools/playtest.py).
MENU = 1                        ; 1: start on the title, choosing a level (src/title.s); 0: play
                                ;   GAME_BANK's map from START_X, START_Y, START_ANGLE at once
                                ;   (test carts), as level LEVEL (the next is LEVEL + 1)
DOOR_START = $00                ; how far open every door starts ($FF: open)
MUSIC_ON = 1                    ; 1: the music plays (test carts: 0, so effects are heard alone)
CARDS = 1                       ; 1: a card before each level and an intermission after its exit
                                ;   (src/title.s); 0 (test carts): straight on, as before them
START_AMMO = 12                 ; rounds at the start (a shot takes one)
STORE_FILL = 0                  ; test carts: Phone Book entries in the store (src/xram.s)
STORE_JUNK = 0                  ;   and leftovers in EXTRA RAM's part
COOP_LEVEL = 0                  ; the level co-op starts on (test carts: tests/carts/coop-*.s)
COOP_X = $0E80                      ;   and its start (0: the map's; test carts: COOP_Y, COOP_A too)
COOP_Y = $0380
COOP_A = 0

        .include "../../src/hw.s"
        .include "../../src/tables.s"
        .include "../../src/ram.s"
        .include "../../src/engine.s"
        .include "../../src/view.s"
        .include "../../src/cast.s"
        .include "../../src/sprites.s"
        .include "../../src/doors.s"
        .include "../../src/hud.s"
        .include "../../src/sound.s"
        .include "../../src/music.s"
        .include "../../src/monsters.s"
        .include "../../src/pickups.s"
        .include "../../src/xram.s"
        .include "../../src/title.s"
        .include "../../src/coop.s"
        .include "../../out/strips.s"     ; the wall and sprite strips (tools/tables.py)
