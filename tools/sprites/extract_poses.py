#!/usr/bin/env python3
"""Extract poses from a sprite sheet PNG.

Usage: python3 extract_poses.py <sprite.png> [output_dir] [--max-size WxH]

Pose data is read from samus_poses.json (next to this script), shaped as
{category: [{"name": str, "pos": [x, y], "size": [w, h]}, ...]}.

Each pose is extracted three times, one per Samus suit:
{name}_power.png, {name}_varia.png and {name}_gravity.png. The suit palettes
are read from the palette block at PALETTE_ORIGIN in the sheet (see below);
for the varia and gravity suits, the power-suit colors that differ between
suits are replaced by the corresponding suit colors.
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops
except ImportError:
    sys.exit("Pillow is required: pip install Pillow")

# Pixels of this RGB color are ignored (made fully transparent).
IGNORE_COLOR = (0x00, 0x00, 0x7F)

POSES_FILE = Path(__file__).parent / "samus_poses.json"

# Suit palettes: a block of PALETTE_BLOCKS_PER_LINE 8x8 solid-color blocks per
# line, starting at PALETTE_ORIGIN. The first three lines are the palettes of
# the power, varia and gravity suits (in SUITS order).
PALETTE_ORIGIN = (378, 1)
PALETTE_BLOCK_SIZE = 8
PALETTE_BLOCKS_PER_LINE = 15
PALETTE_LINES = 3
SUITS = ("power", "varia", "gravity")


def ignore_color(img):
    """Return an RGBA copy where pixels matching IGNORE_COLOR are transparent."""
    rgba = img.convert("RGBA")
    rgb = rgba.convert("RGB")
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, IGNORE_COLOR))
    # mask is 255 exactly where the pixel equals IGNORE_COLOR
    mask = diff.convert("L").point(lambda v: 255 if v == 0 else 0)
    rgba.putalpha(ImageChops.subtract(rgba.getchannel("A"), mask))
    return rgba


def extract_suit_palettes(img):
    """Return the [[r, g, b] per suit] palettes read from the palette block.

    The block starts at PALETTE_ORIGIN and holds PALETTE_BLOCKS_PER_LINE
    8x8 solid-color blocks per line; only the first PALETTE_LINES lines are
    read (power, varia, gravity suits).
    """
    rgb = img.convert("RGB")
    px, py = PALETTE_ORIGIN
    palettes = []
    for line in range(PALETTE_LINES):
        palette = []
        for col in range(PALETTE_BLOCKS_PER_LINE):
            x = px + col * PALETTE_BLOCK_SIZE
            y = py + line * PALETTE_BLOCK_SIZE
            colors = rgb.crop(
                (x, y, x + PALETTE_BLOCK_SIZE, y + PALETTE_BLOCK_SIZE)
            ).getcolors()
            if not colors or len(colors) != 1:
                sys.exit(
                    f"palette block ({col},{line}) at ({x},{y}) is not a single "
                    f"solid color: {colors}"
                )
            palette.append(colors[0][1])
        palettes.append(palette)
    return palettes


def changed_palette_indices(palettes):
    """Indices where the suit palettes are not all equal (i.e. suit colors)."""
    power, varia, gravity = palettes
    return [
        i for i in range(len(power))
        if len({power[i], varia[i], gravity[i]}) > 1
    ]


def recolor(rgba, power_palette, suit_palette, changed):
    """Return an RGBA copy with suit-dependent power colors replaced.

    Single pass: every pixel is mapped through the original-value -> suit-color
    table, so replacements never chain. Pixels of colors shared by all suits
    (and transparent pixels) are untouched.
    """
    mapping = {
        power_palette[i]: suit_palette[i]
        for i in changed
        if power_palette[i] != suit_palette[i]
    }
    if not mapping:
        return rgba
    out = Image.new("RGBA", rgba.size)
    out.putdata([
        mapping.get((r, g, b), (r, g, b)) + (a,)
        for r, g, b, a in rgba.getdata()
    ])
    return out


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Extract poses from a sprite sheet PNG.")
    parser.add_argument("sprite", type=Path, help="sprite sheet PNG")
    parser.add_argument("output_dir", type=Path, nargs="?", default=None,
                        help="output directory (default: ./poses)")
    parser.add_argument("--max-size", metavar="WxH", default=None,
                        help="skip poses whose extracted PNG is wider than W "
                             "or taller than H pixels (e.g. 40x60)")
    args = parser.parse_args(argv)
    if args.max_size is not None:
        m = re.fullmatch(r"(\d+)[xX](\d+)", args.max_size)
        if not m:
            parser.error("--max-size must be WxH, e.g. 40x60")
        args.max_width, args.max_height = int(m.group(1)), int(m.group(2))
    else:
        args.max_width = args.max_height = None
    if args.output_dir is None:
        args.output_dir = Path.cwd() / "poses"
    return args


def main():
    args = parse_args(sys.argv[1:])
    src = args.sprite
    out_dir = args.output_dir

    with open(POSES_FILE, encoding="utf-8") as f:
        poses = json.load(f)

    img = Image.open(src)
    palettes = extract_suit_palettes(img)
    changed = changed_palette_indices(palettes)

    out_dir.mkdir(parents=True, exist_ok=True)
    total = sum(len(e) for e in poses.values())
    count = 0
    for category, entries in poses.items():
        cat_dir = out_dir / category
        cat_dir.mkdir(parents=True, exist_ok=True)
        for pose in entries:
            name = pose["name"]
            x, y = pose["pos"]
            w, h = pose["size"]
            # clamp to image bounds
            x2 = min(x + w, img.width)
            y2 = min(y + h, img.height)
            x = min(x, img.width)
            y = min(y, img.height)
            if x2 <= x or y2 <= y:
                print(f"skip {name}: region ({x},{y},{w},{h}) outside image")
                continue
            if args.max_width is not None and (x2 - x > args.max_width
                                               or y2 - y > args.max_height):
                print(f"skip {name}: size {x2 - x}x{y2 - y} exceeds "
                      f"max size {args.max_width}x{args.max_height}")
                continue
            base = ignore_color(img.crop((x, y, x2, y2)))
            for suit, palette in zip(SUITS, palettes):
                variant = base if suit == "power" else recolor(
                    base, palettes[0], palette, changed)
                variant.save(cat_dir / f"{name}_{suit}.png")
                count += 1

    print(f"extracted {count}/{total * len(SUITS)} poses into {out_dir}")


if __name__ == "__main__":
    main()
