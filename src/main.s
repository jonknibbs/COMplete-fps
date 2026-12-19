; RAYCASTER for the Game.com: the cart's entry file (out/raycaster.tgc).
; Build: gcs asm src/main.s -o out/raycaster.tgc   (or python tools/check.py)
;
; Register use: every routine may change r0-r9 unless its comment says otherwise; r10-r15
; are kept.

        .title "RAYCAST"        ; the name on the BIOS menu (9 characters at most)
        .program_id 0           ; no save record (yet)
        .chip 256K              ; the smallest cart: 32 banks of 8 KiB

        .include "hw.s"
        .include "ram.s"
        .include "engine.s"
        .include "view.s"
