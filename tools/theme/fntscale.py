#!/usr/bin/env python3
"""Make a scaled copy of a Rockbox .fnt (RB12) font.

Every character the source font defines is re-created at SCALE times its size:
  1. rendered from the primary TTF/OTF if that font has the character,
  2. else rendered from the fallback font (e.g. Noto Sans CJK),
  3. else the source glyph bitmap is upscaled.
Sizes are matched to the source font's own glyphs ('H' for the primary
font, '가'/'あ'/'美' for the fallback), so layouts keep their proportions.

usage: fntscale.py SRC.fnt OUT.fnt SCALE [--primary F.ttf] [--fallback F.otf]
"""
import argparse
import struct
import sys

from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont


# ---------------------------------------------------------------- RB12 I/O
class Fnt:
    def __init__(self, path):
        d = open(path, "rb").read()
        assert d[:4] == b"RB12", "not an RB12 font"
        (self.maxwidth, self.height, self.ascent,
         self.depth) = struct.unpack_from("<4H", d, 4)
        (self.first, self.default, self.size, nbits, noff,
         nwidth) = struct.unpack_from("<6I", d, 12)
        self.bits = d[36:36 + nbits]
        p = 36 + nbits
        if noff:
            if nbits >= 0xFFDB:
                p = (p + 3) & ~3
                self.offsets = list(struct.unpack_from("<%dI" % noff, d, p))
                p += 4 * noff
            else:
                p = (p + 1) & ~1
                self.offsets = list(struct.unpack_from("<%dH" % noff, d, p))
                p += 2 * noff
        else:
            self.offsets = None
        self.widths = list(d[p:p + nwidth]) if nwidth else None

    def width(self, code):
        i = code - self.first
        return self.widths[i] if self.widths else self.maxwidth

    def has(self, code):
        """True if code has its own glyph (not the default stand-in)."""
        if not (self.first <= code < self.first + self.size):
            return False
        if code == self.default or self.offsets is None:
            return True
        i, di = code - self.first, self.default - self.first
        return self.offsets[i] != self.offsets[di]

    def glyph(self, code):
        """Glyph as an 'L' image: 255 = ink, 0 = background."""
        i = code - self.first
        w, h = self.width(code), self.height
        img = Image.new("L", (max(w, 1), h), 0)
        if w == 0:
            return img
        px = img.load()
        if self.depth:
            off = self.offsets[i] if self.offsets else i * ((w * h + 1) // 2)
            for n in range(w * h):
                b = self.bits[off + n // 2]
                v = (b >> 4) if n & 1 else (b & 15)
                px[n % w, n // w] = (15 - v) * 17
        else:
            # 1-bit: column bytes, 8 rows per byte, stripes of 8 rows
            off = self.offsets[i] if self.offsets else i * w * ((h + 7) // 8)
            for x in range(w):
                for y in range(h):
                    b = self.bits[off + (y // 8) * w + x]
                    if b & (1 << (y % 8)):
                        px[x, y] = 255
        return img


def write_fnt(path, height, ascent, first, default, glyphs):
    """glyphs: list (index = code - first) of 'L' images or None (missing)."""
    bits = bytearray()
    offsets, widths = [], []
    cache = {}
    for img in glyphs:
        if img is None:
            offsets.append(None)
            widths.append(None)
            continue
        w = img.width
        data = img.tobytes()
        key = (w, data)
        if key in cache:                    # identical glyphs share bits
            offsets.append(cache[key])
            widths.append(w)
            continue
        off = len(bits)
        field, n = 0, 0
        for v in data:
            nib = (255 - v + 8) // 17
            field |= nib << (4 * n)
            n += 1
            if n == 2:
                bits.append(field)
                field, n = 0, 0
        if n:
            bits.append(field)
        cache[key] = off
        offsets.append(off)
        widths.append(w)
    di = default - first
    assert offsets[di] is not None, "default glyph missing"
    offsets = [offsets[di] if o is None else o for o in offsets]
    widths = [widths[di] if w is None else w for w in widths]
    assert max(widths) <= 255, "glyph wider than 255"
    nbits, n = len(bits), len(glyphs)
    long_off = nbits >= 0xFFDB
    out = bytearray(b"RB12")
    out += struct.pack("<4H", max(widths), height, ascent, 1)
    out += struct.pack("<6I", first, default, n, nbits, n, n)
    out += bits
    if long_off:
        out += b"\0" * (((nbits + 3) & ~3) - nbits)
        out += struct.pack("<%dI" % n, *offsets)
    else:
        out += b"\0" * (((nbits + 1) & ~1) - nbits)
        out += struct.pack("<%dH" % n, *offsets)
    out += bytes(widths)
    open(path, "wb").write(out)


# ---------------------------------------------------------------- rendering
def ink_height(img):
    bbox = img.getbbox()
    return 0 if not bbox else bbox[3] - bbox[1]


def pick_size(fontfile, ch, target, lo=4, hi=400):
    """Point size whose rendered `ch` has an ink height closest to target."""
    best, bestd = None, None
    for s in range(lo, hi):
        f = ImageFont.truetype(fontfile, s)
        bb = f.getbbox(ch)
        d = abs((bb[3] - bb[1]) - target)
        if bestd is None or d < bestd:
            best, bestd = s, d
        if bb[3] - bb[1] > target + 2:
            break
    return best


def coverage(fontfile):
    return set(TTFont(fontfile, fontNumber=0, lazy=True).getBestCmap())


def render(font, ch, height, ascent, width=None):
    natural = font.getlength(ch)
    adv = width if width is not None else max(1, round(natural))
    adv = min(adv, 255)
    img = Image.new("L", (adv, height), 0)
    # centre the glyph's own advance in the cell, so a cell wider or
    # narrower than the font's spacing doesn't leave lopsided gaps
    x = (adv - natural) / 2
    ImageDraw.Draw(img).text((x, ascent), ch, font=font, fill=255, anchor="ls")
    return img


def draw_period(digit_one, width, height, ascent):
    """A '.' for a font that has none drawn (Adwaitapod's 66pt clock font
    only draws its digits): a round dot on the baseline, as wide as 1.3x the
    stem of the '1', so it has the font's weight."""
    px = digit_one.load()
    mid = digit_one.height // 2
    stem = sum(1 for x in range(digit_one.width) if px[x, mid] > 127) or 2
    d = max(2.0, stem * 1.3)
    big = 4                                  # draw large, shrink: antialiased
    img = Image.new("L", (width * big, height * big), 0)
    cx = width * big / 2
    ImageDraw.Draw(img).ellipse((cx - d * big / 2, (ascent - d) * big,
                                 cx + d * big / 2, ascent * big), fill=255)
    return img.resize((width, height), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("scale", type=float)
    ap.add_argument("--primary")
    ap.add_argument("--fallback")
    ap.add_argument("--draw-period", action="store_true",
                    help="draw a '.' if the source's is blank (FM frequencies)")
    ap.add_argument("--add-from",
                    help="font for --add: characters the source lacks, sized "
                         "to the source's digits, the rest left as they are")
    ap.add_argument("--add", default="",
                    help="characters to draw with --add-from (the tuner's note names)")
    a = ap.parse_args()

    src = Fnt(a.src)
    k = a.scale
    height, ascent = round(src.height * k), round(src.ascent * k)

    prim = fall = None
    pcov = fcov = set()
    if a.primary:
        ref = "H" if src.has(ord("H")) else next(
            chr(c) for c in range(src.first, src.first + src.size)
            if src.has(c) and ink_height(src.glyph(c)) > 0)
        size = pick_size(a.primary, ref, ink_height(src.glyph(ord(ref))) * k)
        prim, pcov = ImageFont.truetype(a.primary, size), coverage(a.primary)
        print(f"primary {a.primary} at {size}px (ref {ref!r})", file=sys.stderr)
    if a.fallback:
        ref = next((c for c in "가あ美" if src.has(ord(c))), None)
        if ref:
            size = pick_size(a.fallback, ref, ink_height(src.glyph(ord(ref))) * k)
            fall, fcov = ImageFont.truetype(a.fallback, size), coverage(a.fallback)
            print(f"fallback {a.fallback} at {size}px (ref {ref!r})", file=sys.stderr)

    glyphs, stats = [], [0, 0, 0]
    for code in range(src.first, src.first + src.size):
        if not src.has(code):
            glyphs.append(None)
            continue
        ch = chr(code)
        w = round(src.width(code) * k)
        if prim and code in pcov:
            # keep the source advance (scaled) so spacing/tabular digits match
            glyphs.append(render(prim, ch, height, ascent, w))
            stats[0] += 1
        elif fall and code in fcov:
            glyphs.append(render(fall, ch, height, ascent, w))
            stats[1] += 1
        else:
            g = src.glyph(code)
            glyphs.append(g.resize((max(1, w), height), Image.LANCZOS)
                          if src.width(code) else Image.new("L", (0, height)))
            stats[2] += 1
    i = ord(".") - src.first
    if a.draw_period and 0 <= i < src.size and \
            (glyphs[i] is None or glyphs[i].getbbox() is None):    # missing/blank
        glyphs[i] = draw_period(glyphs[ord("1") - src.first],
                                round(src.width(ord(".")) * k), height, ascent)
        print("drew '.'", file=sys.stderr)
    if a.add_from and a.add:
        ref = next(c for c in "0H" if src.has(ord(c)))
        size = pick_size(a.add_from, ref, ink_height(src.glyph(ord(ref))) * k)
        extra = ImageFont.truetype(a.add_from, size)
        for ch in a.add:
            i = ord(ch) - src.first
            assert 0 <= i < src.size, f"{ch!r} is outside the font's range"
            if glyphs[i] is None or glyphs[i].getbbox() is None:
                glyphs[i] = render(extra, ch, height, ascent)
        print(f"added {a.add!r} from {a.add_from} at {size}px (ref {ref!r})", file=sys.stderr)
    write_fnt(a.out, height, ascent, src.first, src.default, glyphs)
    print(f"{a.out}: h={height} asc={ascent} primary={stats[0]} "
          f"fallback={stats[1]} upscaled={stats[2]}", file=sys.stderr)


if __name__ == "__main__":
    main()
