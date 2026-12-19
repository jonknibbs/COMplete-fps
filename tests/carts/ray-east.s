; The box room from (4, 4.5), facing east: quadrant 0, standing on an x grid line (its first x crossing is a whole cell away).
GAME_MAP = map_box
START_X = $0400
START_Y = $0480
START_ANGLE = $00

        .include "../../src/hw.s"
        .include "../../src/tables.s"
        .include "../../src/ram.s"
        .include "../../src/engine.s"
        .include "../../src/view.s"
        .include "../../src/cast.s"
        .include "../../src/sprites.s"
        .include "../../out/strips.s"     ; the wall and sprite strips (tools/tables.py)
