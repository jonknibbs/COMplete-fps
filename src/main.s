; RAYCASTER for the Game.com: the cart's entry file (out/raycaster.tgc).
; Build: gcs asm src/main.s -o out/raycaster.tgc   (or python tools/check.py)
;
; Register use: every routine may change r0-r9 unless its comment says otherwise; r10-r15
; are kept.
;
; Test carts (tests/carts/) are entry files too: they set the same constants and include
; the same files, from ../../src/ (.include paths are relative to the entry file).

GAME_MAP = map_start            ; the map played (maps/start.txt)
START_X = $0280                 ; where the player starts: x, y (8.8) and angle
START_Y = $0E80
START_ANGLE = $C0               ; north

        .include "hw.s"
        .include "tables.s"
        .include "ram.s"
        .include "engine.s"
        .include "view.s"
        .include "cast.s"
