#!/usr/bin/env python3
"""The FM screen's tile (the frequency sits on it): a rounded square in the
theme's blue with anti-aliased corners, as a 32-bit alpha BMP.

usage: fm_tile.py OUT.bmp SIZE RADIUS [RRGGBB]
(Y2: 240 px, radius 12 = the album art's 160 px / 8 px at 1.5x)"""
import sys
from PIL import Image, ImageDraw
sys.path.insert(0, __import__("os").path.dirname(__file__))
from themescale import save_bmp32


def tile(size, radius, colour):
    big = 4                                   # draw large, shrink: smooth edges
    mask = Image.new("L", (size * big, size * big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * big - 1, size * big - 1),
                                           radius * big, fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    img = Image.new("RGBA", (size, size), tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4)) + (0,))
    img.putalpha(mask)
    return img


if __name__ == "__main__":
    out, size, radius = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    save_bmp32(tile(size, radius, sys.argv[4] if len(sys.argv) > 4 else "3584e4"), out)
