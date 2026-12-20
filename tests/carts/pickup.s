; The lair map from (2.5, 8.5), facing south (angle $40): a health pack 4 cells ahead at
; (2.5, 12.5), a box of rounds behind it at (2.5, 13.5); the monsters east and north, unseen.
GAME_BANK = bank(map_lair)
START_X = $0280
START_Y = $0880
START_ANGLE = $40
MENU = 0                        ; straight into play (src/main.s)
LEVEL = 0                       ; the level it counts as: an exit goes on to LEVEL + 1
DOOR_START = $00                ; how far open every door starts ($FF: open)
MUSIC_ON = 0                    ; 1: the music plays (test carts: 0, so effects are heard alone)
CARDS = 0                       ; 1: a card before each level and an intermission after its exit
                                ;   (src/title.s); 0 (test carts): straight on, as before them
START_AMMO = 12                 ; rounds at the start (a shot takes one)
STORE_FILL = 0                  ; test carts: Phone Book entries in the store (src/xram.s)
STORE_JUNK = 0                  ;   and leftovers in EXTRA RAM's part
COOP_LEVEL = 0                  ; the level co-op starts on (test carts: tests/carts/coop-*.s)
COOP_X = 0                      ;   and its start (0: the map's; test carts: COOP_Y, COOP_A too)
COOP_Y = 0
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
