#!/usr/bin/env python3
"""Scale a Rockbox theme (wps/sbs/cfg + bitmaps) by a factor, e.g. 320x240 -> 480x360.

usage: themescale.py SRC_ROOT OUT_ROOT THEME_NAME SCALE [--wps FILE] [--sbs FILE] [--fms FILE]

SRC_ROOT / OUT_ROOT are directories containing .rockbox/.  Fonts are not made
here (see fntscale.py); font references N-Name.fnt become round(N*SCALE)-Name.fnt.
"""
import argparse
import math
import os
import re
import shutil
import struct

from PIL import Image

K = 1.5


def R(v):
    """Round half away from zero (keeps symmetric layouts symmetric)."""
    return int(math.floor(abs(v) * K + 0.5)) * (1 if v >= 0 else -1)


def is_int(s):
    return re.fullmatch(r"-?\d+", s.strip()) is not None


def F(v):
    """Floor of v*K (for positions/edges)."""
    return int(math.floor(v * K))


def scale_box(p, xi, yi, wi, hi):
    """Scale x,y,w,h at the given indices.  Edges (x and x+w) are scaled with
    floor(), so boxes that touched before still touch, and anything that fit
    inside a box before still fits (the parser rejects e.g. a bar taller
    than its viewport).  Negative sizes (relative to the right/bottom edge)
    and '-' are scaled as plain sizes / left alone."""
    for a, b in ((xi, wi), (yi, hi)):
        has_a = a is not None and a < len(p) and is_int(p[a])
        has_b = b is not None and b < len(p) and is_int(p[b])
        if has_a:
            x = int(p[a])
            if has_b and int(p[b]) > 0 and x >= 0:
                w = int(p[b])
                p[b] = str(F(x + w) - F(x))
            elif has_b:
                p[b] = str(R(int(p[b])))
            p[a] = str(F(x) if x >= 0 else R(x))
        elif has_b:
            w = int(p[b])
            p[b] = str(F(w) if w > 0 else R(w))
    return p


# tag -> (x, y, w, h) parameter indices (None = not present)
BOX_TAGS = {
    "V": (0, 1, 2, 3),
    "Vl": (1, 2, 3, 4),
    "Vi": (1, 2, 3, 4),
    "Cl": (0, 1, 2, 3),
    "dr": (0, 1, 2, 3),
    "pb": (0, 1, 2, 3),
    "pv": (0, 1, 2, 3),
    "pR": (0, 1, 2, 3),
    "tr": (0, 1, 2, 3),     # FM signal strength bar
    "xl": (2, 3, None, None),
    "x": (2, 3, None, None),
}
TAG_RE = re.compile(r"%(Vl|Vi|V|Cl|dr|pb|pv|pR|tr|xl|x|Lb|Fl|St)\(([^()]*)\)")


def font_name(name):
    m = re.match(r"(\d+)(-.*\.fnt)$", name)
    return f"{R(int(m.group(1)))}{m.group(2)}" if m else name


def scale_skin(text, strips):
    def sub(m):
        tag, p = m.group(1), m.group(2).split(",")
        if tag == "xl":
            # %xl(label,file[,n]) or %xl(label,file,x,y[,n]): with 3 params
            # the third is the sub-image count, not a position
            n = 1
            if len(p) == 3:
                n = int(p[2]) if is_int(p[2]) else 1
            else:
                p = scale_box(p, 2, 3, None, None)
                if len(p) > 4 and is_int(p[4]):
                    n = int(p[4])
            strips[p[1].strip()] = max(strips.get(p[1].strip(), 1), n)
        elif tag == "St":
            # %St(setting) is a value; %St(x,y,w,h,...,setting,name) is a bar
            if len(p) >= 4 and all(is_int(q) or q.strip() == "-" for q in p[:4]):
                p = scale_box(p, 0, 1, 2, 3)
                for q in p[4:]:
                    if q.strip().lower().endswith(".bmp"):
                        strips.setdefault(q.strip(), 1)
        elif tag in BOX_TAGS:
            p = scale_box(p, *BOX_TAGS[tag])
            if tag in ("pb", "pv", "pR", "tr"):
                for q in p[4:]:
                    if q.strip().lower().endswith(".bmp"):
                        strips.setdefault(q.strip(), 1)
        elif tag == "Lb":
            p = [p[0]] + [str(R(int(q))) if is_int(q) else q for q in p[1:]]
        elif tag == "Fl":
            p[1] = font_name(p[1].strip())
        return f"%{tag}(" + ",".join(p) + ")"
    # comments (#...) are left alone
    out = []
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("#"):
            out.append(line)
        else:
            out.append(TAG_RE.sub(sub, line))
    return "".join(out)


def scale_cfg(text):
    def sub(m):
        return m.group(1) + font_name(m.group(2))
    return re.sub(r"^(font:\s*/\.rockbox/fonts/)(\S+)", sub, text, flags=re.M)


# ---------------------------------------------------------------- bitmaps
def save_bmp32(img, path):
    """32-bit BI_RGB BMP with alpha in the 4th byte (Rockbox detects it)."""
    w, h = img.size
    px = img.load()
    rows = bytearray()
    for y in range(h - 1, -1, -1):
        for x in range(w):
            r, g, b, a = px[x, y]
            rows += bytes((b, g, r, a))
    hdr = struct.pack("<2sIHHI", b"BM", 54 + len(rows), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 32, 0, len(rows), 2835, 2835, 0, 0)
    open(path, "wb").write(hdr + dib + rows)


def to_rgba(im):
    """Theme bitmap -> RGBA, with magenta (Rockbox's transparent colour) as alpha 0."""
    if im.mode == "RGBA":
        return im, True
    if im.mode == "1":
        return im.convert("RGBA"), False
    rgb = im.convert("RGB")
    rgba = rgb.convert("RGBA")
    px = rgba.load()
    transp = False
    for y in range(rgba.height):
        for x in range(rgba.width):
            if px[x, y][:3] == (255, 0, 255):
                px[x, y] = (0, 0, 0, 0)
                transp = True
    return rgba, transp


def scale_bitmap(src, dst, n):
    im = Image.open(src)
    mono = im.mode == "1"
    rgba, transp = to_rgba(im)
    w, h = rgba.size
    if h % n:
        print(f"  ! {os.path.basename(src)}: height {h} not divisible by {n}; using 1")
        n = 1
    sh = h // n
    nw, nsh = max(1, R(w)), max(1, R(sh))
    out = Image.new("RGBA", (nw, nsh * n))
    for i in range(n):
        part = rgba.crop((0, i * sh, w, (i + 1) * sh))
        if mono:
            part = part.resize((nw, nsh), Image.NEAREST)
        else:
            # premultiplied resize so transparent pixels don't bleed colour
            part = part.convert("RGBa").resize((nw, nsh), Image.LANCZOS).convert("RGBA")
        out.paste(part, (0, i * nsh))
    if mono:
        out.convert("L").point(lambda v: 255 if v >= 128 else 0).convert("1").save(dst)
    elif transp or im.mode == "RGBA":
        save_bmp32(out, dst)
    else:
        out.convert("RGB").save(dst)
    return f"{w}x{h} -> {nw}x{nsh * n} ({n} part{'s' if n > 1 else ''})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("theme")
    ap.add_argument("scale", type=float)
    ap.add_argument("--wps", help="use this .wps instead of the one in SRC")
    ap.add_argument("--sbs", help="use this .sbs instead of the one in SRC")
    ap.add_argument("--fms", help="the FM radio screen (the original theme has none)")
    ap.add_argument("--sub", action="append", default=[], metavar="OLD::NEW",
                    help="replace text in the wps/sbs (after scaling)")
    a = ap.parse_args()
    global K
    K = a.scale

    s, o, t = (os.path.join(a.src, ".rockbox"), os.path.join(a.out, ".rockbox"), a.theme)
    for d in ("wps/" + t, "themes", "icons", "fonts"):
        os.makedirs(os.path.join(o, d), exist_ok=True)

    strips = {}
    hits = {sub: 0 for sub in a.sub}
    for ext in ("wps", "sbs") + (("fms",) if a.fms else ()):
        src = getattr(a, ext) or os.path.join(s, "wps", f"{t}.{ext}")
        text = scale_skin(open(src, encoding="utf-8").read(), strips)
        for sub in a.sub:
            old, new = sub.split("::", 1)
            print(f"  {ext}: {text.count(old)}x {old!r} -> {new!r}")
            hits[sub] += text.count(old)
            text = text.replace(old, new)
        open(os.path.join(o, "wps", f"{t}.{ext}"), "w", encoding="utf-8").write(text)
        print(f"scaled {t}.{ext}")
    unused = [sub for sub, n in hits.items() if n == 0]
    if unused:      # the theme changed: a fix would silently not apply
        raise SystemExit(f"--sub matched nothing: {unused}")
    cfg = open(os.path.join(s, "themes", f"{t}.cfg"), encoding="utf-8").read()
    cfg = scale_cfg(cfg)
    if a.fms and "\nfms:" not in "\n" + cfg:
        cfg = cfg.replace(f"wps: /.rockbox/wps/{t}.wps\n",
                          f"wps: /.rockbox/wps/{t}.wps\nfms: /.rockbox/wps/{t}.fms\n", 1)
    open(os.path.join(o, "themes", f"{t}.cfg"), "w", encoding="utf-8").write(cfg)

    bdir = os.path.join(s, "wps", t)
    for f in sorted(os.listdir(bdir)):
        if f.lower().endswith(".bmp"):
            info = scale_bitmap(os.path.join(bdir, f), os.path.join(o, "wps", t, f),
                                strips.get(f, 1))
            print(f"  {f}: {info}")
    # list iconsets: 16px-tall icons stacked vertically
    for f in os.listdir(os.path.join(s, "icons")):
        if f.lower().endswith(".bmp"):
            im = Image.open(os.path.join(s, "icons", f))
            info = scale_bitmap(os.path.join(s, "icons", f), os.path.join(o, "icons", f),
                                im.height // 16)
            print(f"  icons/{f}: {info}")
    for f in os.listdir(os.path.join(s, "fonts")):
        if f.lower().endswith(".txt"):
            shutil.copy(os.path.join(s, "fonts", f), os.path.join(o, "fonts", f))
    unused = sorted(set(strips) - set(os.listdir(bdir)))
    if unused:
        print("referenced but missing:", unused)


if __name__ == "__main__":
    main()
