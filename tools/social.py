"""Draws the repository's social preview (GitHub, Settings, Social preview) and the README's
banner: docs/social-preview.png, 1280x640, in the card style of the COMplete family's
previews (Ants vs Marbles, the studio, the emulator): the name, what it is, the game's
features as chips, and four screens from docs/images/.

    python tools/social.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "editor" / "fonts"
OUT = ROOT / "docs" / "social-preview.png"

W, H = 1280, 640
BG, DOT = (22, 24, 22), (38, 42, 36)
WHITE, GREEN = (240, 242, 236), (217, 255, 140)
SUB, URL = (220, 224, 214), (120, 126, 116)
CHIP_FILL, CHIP_EDGE, CHIP_TEXT = (28, 34, 28), (35, 90, 45), (190, 230, 150)

SCREENS = ["title", "crowd", "gate", "intermission"]
SW, SH = 320, 256  # each screen: the 200x160 LCD at 1.6x

CHIPS = [
    "3 levels", "Textured walls", "Doors + keys",
    "Monsters + brutes", "A shotgun", "Health + rounds",
    "Two-player co-op", "Music + sound",
    "Level creator", "Hand-written SM8521 asm", "MIT",
]


def mono(size: int) -> ImageFont.FreeTypeFont:
    """A monospaced face for the chips: Consolas on Windows, DejaVu elsewhere."""
    for name in ["consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc"]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def screen(name: str) -> Image.Image:
    im = Image.open(ROOT / "docs" / "images" / f"{name}.png").convert("RGB")
    return im.resize((SW, SH), Image.Resampling.BOX)


def rounded(im: Image.Image, r: int) -> Image.Image:
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1], r, fill=255)
    out = Image.new("RGBA", im.size)
    out.paste(im, (0, 0), mask)
    return out


def draw() -> Image.Image:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for y in range(14, H, 30):
        for x in range(14, W, 30):
            d.rectangle([x, y, x + 1, y + 1], fill=DOT)

    # the screens, a 2x2 grid on the right
    gap = 20
    gx, gy = W - 48 - (2 * SW + gap), (H - (2 * SH + gap)) // 2
    for k, name in enumerate(SCREENS):
        x, y = gx + (k % 2) * (SW + gap), gy + (k // 2) * (SH + gap)
        shot = rounded(screen(name), 10)
        im.paste(shot, (x, y), shot)

    # the name, what it is, the chips, the address
    semi = lambda s: ImageFont.truetype(str(FONTS / "Inter-SemiBold.ttf"), s)
    left = 64
    d.text((left, 52), "COMplete", font=semi(92), fill=WHITE)
    d.text((left, 144), "FPS", font=semi(92), fill=GREEN)
    d.text((left, 252), "Homebrew for the Tiger Game.com", font=semi(28), fill=SUB)
    font = mono(16)
    x, y, right = left, 306, gx - 32
    for chip in CHIPS:
        w = int(d.textlength(chip, font=font)) + 24
        if x + w > right:
            x, y = left, y + 40
        d.rounded_rectangle([x, y, x + w, y + 30], 15, fill=CHIP_FILL, outline=CHIP_EDGE, width=2)
        d.text((x + 12, y + 15), chip, font=font, fill=CHIP_TEXT, anchor="lm")
        x += w + 10
    d.text((left, 590), "github.com/jonknibbs/COMplete-fps", font=semi(20), fill=URL, anchor="lm")
    return im


if __name__ == "__main__":
    draw().save(OUT, optimize=True)
    print(OUT.relative_to(ROOT))
