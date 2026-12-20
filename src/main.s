; COMplete FPS for the Game.com: the cart's entry file (out/complete-fps.tgc).
; Build: python tools/check.py (or python tools/tables.py, which makes the wall strips in
; out/, then gcs asm src/main.s -o out/complete-fps.tgc)
;
; Register use: every routine may change r0-r9 unless its comment says otherwise; r10-r15
; are kept.
;
; Test carts (tests/carts/) are entry files too: they set the same constants (with MENU 0,
; their own map, pose and level) and include the same files, from ../../src/ (.include
; paths are relative to the entry file).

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
COOP_X = 0                      ;   and its start (0: the map's; test carts: COOP_Y, COOP_A too)
COOP_Y = 0
COOP_A = 0

        .include "hw.s"
        .include "tables.s"
        .include "ram.s"
        .include "engine.s"
        .include "view.s"
        .include "cast.s"
        .include "sprites.s"
        .include "doors.s"
        .include "hud.s"
        .include "sound.s"
        .include "music.s"
        .include "monsters.s"
        .include "pickups.s"
        .include "xram.s"
        .include "title.s"
        .include "coop.s"
        .include "../out/strips.s"     ; the wall and sprite strips (tools/tables.py)
