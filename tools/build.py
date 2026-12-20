"""Build the game's cart, out/complete-fps.tgc, from the art and maps as they are now: the
tables, the level creator's rules and the strips first (tools/tables.py), then gcs. The level
creator's "Build the cart" runs this. Tests nothing: tools/check.py does that.

    python tools/build.py
"""

import sys

import common
import tables


def main() -> int:
    tables.main()
    common.tools_ok()
    cart, err = common.build(common.GAME_SOURCE)
    if err:
        print(err)
        return 1
    print(f"built {cart.relative_to(common.ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
