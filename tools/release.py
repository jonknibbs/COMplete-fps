"""Make a release's files in out/release/: the cart under its release name, `COMplete FPS (2026)
(Homebrew).tgc`, its colour pack for the COMplete emulator beside it (`.gcpack`, from
tools/colour.py), and notes.md, the release's text: its section of CHANGELOG.md and how to
play it. Runs every test first (tools/check.py); a failure stops it. docs/release.md has the
steps around it.

    python tools/release.py              # the newest version in CHANGELOG.md
    python tools/release.py --no-tests   # trust the last check.py
"""

import argparse
import re
import shutil
import subprocess
import sys
import zlib

import common

NAME = "COMplete FPS (2026) (Homebrew)"
CHANGELOG = common.ROOT / "CHANGELOG.md"
RELEASE = common.OUT / "release"
REPO = "https://github.com/jonknibbs/COMplete-fps"

HOW_TO_PLAY = f"""**To play**

1. Download `{NAME}.tgc` below.
2. Get the [COMplete emulator](https://github.com/jonknibbs/COMplete/releases), 0.2.5 or later.
3. Follow [Playing it in the emulator]({REPO}#playing-it-in-the-emulator) in the README. No
   console BIOS dumps are needed.

**In colour:** `{NAME}.gcpack` colours it in COMplete. Copy it into COMplete's
`colour-packs` folder as `CRC.gcpack`, the cart's CRC32; [In colour]({REPO}#in-colour) in the
README says where that folder is.
"""


def section(version: str | None) -> tuple[str, str]:
    """The version (the newest if None) and its CHANGELOG.md section, without its heading."""
    text = CHANGELOG.read_text(encoding="utf-8")
    heads = list(re.finditer(r"^## (\S+) \(([^)]*)\)\s*$", text, re.M))
    for i, h in enumerate(heads):
        if version is None or h.group(1) == version:
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            return h.group(1), text[h.end():end].strip()
    raise SystemExit(f"CHANGELOG.md has no section for {version}")


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=common.ROOT, capture_output=True, text=True)
    return out.stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", help="the CHANGELOG.md section to release (default: the newest)")
    ap.add_argument("--no-tests", action="store_true", help="skip tools/check.py")
    args = ap.parse_args()
    version, notes = section(args.version)

    if git("status", "--porcelain"):
        print("warning: the working tree has uncommitted changes; a release is made from a commit")
    if not args.no_tests:
        if subprocess.run([sys.executable, str(common.ROOT / "tools" / "check.py")], cwd=common.ROOT).returncode:
            print("not released: tools/check.py failed")
            return 1
    else:
        build = subprocess.run([sys.executable, str(common.ROOT / "tools" / "build.py")], cwd=common.ROOT)
        if build.returncode:
            return 1

    RELEASE.mkdir(parents=True, exist_ok=True)
    cart = RELEASE / f"{NAME}.tgc"
    shutil.copyfile(common.GAME_CART, cart)
    data = cart.read_bytes()
    crc = zlib.crc32(data) & 0xFFFFFFFF
    (RELEASE / "notes.md").write_text(
        f"COMplete FPS for the Tiger Game.com, version {version}.\n\n{notes}\n\n{HOW_TO_PLAY.replace('CRC.gcpack', f'{crc:08X}.gcpack')}",
        encoding="utf-8",
    )
    pack = RELEASE / f"{NAME}.gcpack"
    if subprocess.run([sys.executable, str(common.ROOT / "tools" / "colour.py"), "--cart",
                       str(common.GAME_CART), "-o", str(pack)], cwd=common.ROOT).returncode:
        return 1
    print(f"version {version}, commit {git('rev-parse', '--short', 'HEAD')}")
    print(f"{cart.relative_to(common.ROOT).as_posix()}: {len(data)} bytes, CRC32 {crc:08X}")
    print(f"{pack.relative_to(common.ROOT).as_posix()}: its colour pack, installed as {crc:08X}.gcpack")
    print(f"{(RELEASE / 'notes.md').relative_to(common.ROOT).as_posix()}: the release's text")
    return 0


if __name__ == "__main__":
    sys.exit(main())
