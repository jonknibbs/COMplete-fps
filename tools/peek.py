"""Run a cart headless and print RAM values by label: a one-off probe that costs one line.

    python tools/peek.py pa px:2 draws:2 --open-bios --frames 120 --press 60:right:60
    python tools/peek.py ticks --source tests/carts/x.s --open-bios --frames 60

LABEL prints one byte; LABEL:N prints N bytes; LABEL+K starts K bytes in. Labels come from
the cart's .sym file; hex addresses work too. --source defaults to src/main.s. --open-bios
runs on the emulator's open BIOS (no launch tap: the game runs from frame 1). Every other
option is passed to `gc-cli run` (--press, --tap, --dma-timing ...).
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from common import EMULATOR, GAME_SOURCE, GC_CLI, address, build, source_path, symbols, tools_ok

# `gc-cli run` options that take no value; every other option takes the next word.
FLAGS = {"--dma-timing", "--mame-irq", "--bios-colour", "--modem", "--audio-speaker",
         "--hard-sample-starts"}


def main() -> int:
    argv = sys.argv[1:]
    labels, run_args, source, roms = [], [], GAME_SOURCE, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--source":
            source = source_path(argv[i + 1])
            i += 2
        elif a == "--open-bios":
            roms = ["--roms", EMULATOR / "demo"]
            i += 1
        elif a == "--roms":
            roms = ["--roms", argv[i + 1]]
            i += 2
        elif a.startswith("--"):
            run_args.append(a)
            i += 1
            if a not in FLAGS and "=" not in a and i < len(argv) and not argv[i].startswith("--"):
                run_args.append(argv[i])  # the option's value
                i += 1
        else:
            labels.append(a)
            i += 1
    if not labels:
        print(__doc__)
        return 2
    tools_ok()
    cart, err = build(source)
    if err:
        print(err)
        return 1
    syms = symbols(cart)
    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp) / "peek.gcs"
        r = subprocess.run([GC_CLI, "run", "--cart", cart, "--save-state", state, *roms, *run_args],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print((r.stderr or r.stdout).strip())
            return 1
        out = []
        for lab in labels:
            name, _, count = lab.partition(":")
            addr = address(name, syms)
            n = int(count or 1)
            r = subprocess.run([GC_CLI, "dump", "--region", "cpu", "--cart", cart,
                                "--load-state", state, *roms, "--offset", f"{addr:X}",
                                "--count", str(n), "-o", Path(tmp) / "b"],
                               capture_output=True, text=True)
            if r.returncode != 0:
                print((r.stderr or r.stdout).strip())
                return 1
            data = (Path(tmp) / "b").read_bytes()
            out.append(f"{name}={data.hex(' ').upper()}")
        print("  ".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
