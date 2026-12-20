"""Paths and helpers shared by the tools: where gcs and gc-cli are, building a cart, reading
its .sym file. Override the tool paths with GC_STUDIO, GC_EMULATOR, GCS and GC_CLI."""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
PROJECTS = ROOT.parent
STUDIO = Path(os.environ.get("GC_STUDIO", PROJECTS / "Game.com development tooling"))
EMULATOR = Path(os.environ.get("GC_EMULATOR", PROJECTS / "Game.com Recomp" / "emulator"))
EXE = ".exe" if os.name == "nt" else ""
GCS = Path(os.environ.get("GCS", STUDIO / "target" / "release" / f"gcs{EXE}"))
GC_CLI = Path(os.environ.get("GC_CLI", EMULATOR / "target" / "release" / f"gc-cli{EXE}"))

# The release cart and where it is built.
GAME_SOURCE = ROOT / "src" / "main.s"
GAME_CART = OUT / "complete-fps.tgc"


def need(tool: Path, how: str) -> None:
    if not tool.exists():
        sys.exit(f"missing {tool}\n  {how}")


def tools_ok() -> None:
    need(GCS, f"build it: cargo build --release -p gcs  (in {STUDIO}), or set GCS")
    need(GC_CLI, f"build it: cargo build --release -p gc-cli  (in {EMULATOR}), or set GC_CLI")


def source_path(spec: str) -> Path:
    """A scenario's `source`, relative to this repo."""
    return ROOT / spec


def cart_for(source: Path) -> Path:
    """Where a source's cart goes: out/complete-fps.tgc for the game, out/carts/<stem>.tgc otherwise."""
    if source.resolve() == GAME_SOURCE.resolve():
        return GAME_CART
    return OUT / "carts" / f"{source.stem}.tgc"


def build(source: Path) -> tuple[Path, str | None]:
    """Make the wall strips if they are stale (tools/tables.py), assemble `source` and check
    its header. Returns the cart and an error line, if any."""
    import tables
    tables.ensure_strips()
    cart = cart_for(source)
    cart.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([GCS, "asm", source, "-o", cart], capture_output=True, text=True)
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip().splitlines()
        return cart, f"ASM  {source.name}: " + "; ".join(msg[:5])
    r = subprocess.run([GCS, "cartinfo", cart], capture_output=True, text=True)
    if r.returncode != 0:
        return cart, f"HDR  {source.name}: {(r.stdout + r.stderr).strip()}"
    return cart, None


def symbols(cart: Path) -> dict[str, int]:
    """Labels from the .sym file beside `cart`: `BB:AAAA name` or `--:AAAA name`."""
    syms = {}
    sym = cart.with_suffix(".sym")
    if sym.exists():
        for line in sym.read_text().splitlines():
            m = re.match(r"^(\S\S):([0-9A-Fa-f]{4})\s+(\S+)$", line.strip())
            if m:
                syms[m.group(3)] = int(m.group(2), 16)
    return syms


def address(expr: str, syms: dict[str, int]) -> int:
    """`label`, `label+N` or a hex address."""
    m = re.match(r"^@?([A-Za-z_.][\w.]*)(?:\+(\d+))?$", expr)
    if m and m.group(1) in syms:
        return syms[m.group(1)] + int(m.group(2) or 0)
    try:
        return int(expr.lstrip("$"), 16)
    except ValueError:
        sys.exit(f"unknown label or address: {expr}")
