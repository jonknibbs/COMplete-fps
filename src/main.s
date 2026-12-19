; RAYCASTER for the Game.com: the cart's entry file (out/raycaster.tgc).
; Build: python tools/check.py (or python tools/tables.py, which makes the wall strips in
; out/, then gcs asm src/main.s -o out/raycaster.tgc)
;
; Register use: every routine may change r0-r9 unless its comment says otherwise; r10-r15
; are kept.
;
; Test carts (tests/carts/) are entry files too: they set the same constants and include
; the same files, from ../../src/ (.include paths are relative to the entry file).

GAME_BANK = bank(map_start)     ; the map played (maps/start.txt): its bank, mapped at MMU4
START_X = $0280                 ; where the player starts: x, y (8.8) and angle
START_Y = $0E80
START_ANGLE = $C0               ; north
DOOR_START = $00                ; how far open every door starts ($FF: open)
MUSIC_ON = 1                    ; 1: the music plays (test carts: 0, so effects are heard alone)
START_AMMO = 12                 ; rounds at the start (a shot takes one)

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
        .include "../out/strips.s"     ; the wall and sprite strips (tools/tables.py)
