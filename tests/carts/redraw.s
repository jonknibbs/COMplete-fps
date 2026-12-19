; The box room from (9.2, 9.84), facing north (angle $C4): the pose where scenario `wander`
; ends after walking and turning from ray-q1's pose. Drawn whole here, its picture is the
; one `wander` must have built up a few changed columns at a time.
GAME_MAP = map_box
START_X = $0933
START_Y = $09D7
START_ANGLE = $C4

        .include "../../src/hw.s"
        .include "../../src/tables.s"
        .include "../../src/ram.s"
        .include "../../src/engine.s"
        .include "../../src/view.s"
        .include "../../src/cast.s"
