#!/usr/bin/env python3
"""Extract poses from a sprite sheet PNG.

Usage: python3 extract_poses.py <sprite.png> [output_dir]

Pose data is read from samus_poses.json (next to this script), shaped as
{category: [{"name": str, "pos": [x, y], "size": [w, h]}, ...]}.
"""

import json
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops
except ImportError:
    sys.exit("Pillow is required: pip install Pillow")

# Pixels of this RGB color are ignored (made fully transparent).
IGNORE_COLOR = (0x00, 0x00, 0x7F)

POSES_FILE = Path(__file__).parent / "samus_poses.json"


def ignore_color(img):
    """Return an RGBA copy where pixels matching IGNORE_COLOR are transparent."""
    rgba = img.convert("RGBA")
    rgb = rgba.convert("RGB")
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, IGNORE_COLOR))
    # mask is 255 exactly where the pixel equals IGNORE_COLOR
    mask = diff.convert("L").point(lambda v: 255 if v == 0 else 0)
    rgba.putalpha(ImageChops.subtract(rgba.getchannel("A"), mask))
    return rgba


def main():
    if len(sys.argv) < 2:
        sys.exit(f"usage: {sys.argv[0]} <sprite.png> [output_dir]")

    src = Path(sys.argv[1])
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.cwd() / "poses"

    with open(POSES_FILE, encoding="utf-8") as f:
        poses = json.load(f)

    img = ignore_color(Image.open(src))

    out_dir.mkdir(parents=True, exist_ok=True)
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
            img.crop((x, y, x2, y2)).save(cat_dir / f"{name}.png")
            count += 1

    print(f"extracted {count}/{sum(len(e) for e in poses.values())} poses into {out_dir}")


if __name__ == "__main__":
    main()
