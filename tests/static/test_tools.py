#!/usr/bin/env python3
"""Unit tests for the theme scaler, the font scaler and the library helpers."""
import os
import sys
import tempfile

from PIL import Image

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "theme"))
sys.path.insert(0, os.path.join(REPO, "tools", "library"))
sys.path.insert(0, os.path.join(REPO, "tests", "fixtures"))

import themescale  # noqa: E402
import fntscale  # noqa: E402
from pfhash import pf_name_hash  # noqa: E402
from make_fixtures import fix_path_part  # noqa: E402

failures = checks = 0


def check(cond, msg):
    global failures, checks
    checks += 1
    if not cond:
        failures += 1
        print("  FAIL", msg)


def eq(got, want, msg):
    check(got == want, f"{msg}: got {got!r}, want {want!r}")


def test_themescale():
    themescale.K = 1.5
    sb = themescale.scale_box
    eq(sb(["10", "20", "160", "160"], 0, 1, 2, 3), ["15", "30", "240", "240"], "plain box")
    eq(sb(["0", "0", "-", "-"], 0, 1, 2, 3), ["0", "0", "-", "-"], "'-' kept")
    eq(sb(["4", "28", "-4", "-"], 0, 1, 2, 3), ["6", "42", "-6", "-"], "negative size")
    # edges are floored, so a child that fit before still fits
    x, w = 3, 5
    px, pw = sb([str(x), "0", str(w), "1"], 0, 1, 2, 3)[0::2]
    cx, cw = sb(["0", "0", str(w), "1"], 0, 1, 2, 3)[0::2]
    check(int(cw) <= int(pw), "child at origin fits parent after scaling")
    # boxes that touched still touch
    a = sb(["0", "0", "7", "1"], 0, 1, 2, 3)
    b = sb(["7", "0", "9", "1"], 0, 1, 2, 3)
    eq(int(a[0]) + int(a[2]), int(b[0]), "adjacent boxes stay adjacent")
    eq(themescale.font_name("18-Cantarell-Regular.fnt"), "27-Cantarell-Regular.fnt", "font name")
    eq(themescale.font_name("150-Adwaitapod-Icons.fnt"), "225-Adwaitapod-Icons.fnt", "font name 2")

    strips = {}
    out = themescale.scale_skin(
        "%xl(B,BatteryStatus.bmp,12)\n"
        "%xl(H,Hours.bmp,189,77,12)\n"
        "%xl(P,PlayerFallback.bmp,10,20)\n"
        "%St(0,0,242,14,Slider.bmp,slider,Slider,backdrop,SliderBack,setting,volume)\n"
        "%St(battery display)\n"
        "%Fl(3,18-Cantarell-Bold.fnt)\n"
        "%Vl(T,44,3,232,20,3)%s%ac%Lt\n"
        "%Cl(10,20,160,160)\n"
        "# %V(10,10,10,10,-) in a comment\n", strips)
    lines = out.splitlines()
    eq(lines[0], "%xl(B,BatteryStatus.bmp,12)", "3-param %xl: count not scaled")
    eq(lines[1], "%xl(H,Hours.bmp,283,115,12)", "5-param %xl: position scaled, count kept")
    eq(lines[2], "%xl(P,PlayerFallback.bmp,15,30)", "4-param %xl")
    eq(lines[3], "%St(0,0,363,21,Slider.bmp,slider,Slider,backdrop,SliderBack,setting,volume)", "setting bar")
    eq(lines[4], "%St(battery display)", "setting value untouched")
    eq(lines[5], "%Fl(3,27-Cantarell-Bold.fnt)", "font load renamed")
    eq(lines[6], "%Vl(T,66,4,348,30,3)%s%ac%Lt", "labelled viewport")
    eq(lines[7], "%Cl(15,30,240,240)", "album art")
    eq(lines[8], "# %V(10,10,10,10,-) in a comment", "comments untouched")
    eq(strips.get("BatteryStatus.bmp"), 12, "strip count recorded")
    eq(strips.get("Hours.bmp"), 12, "strip count recorded (5-param)")

    # bitmap strips scale per sub-image, magenta becomes alpha
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "s.bmp")
        im = Image.new("RGB", (10, 30), (255, 0, 255))
        for i in range(3):
            im.paste((10 * i, 100, 200), (2, 10 * i + 2, 8, 10 * i + 8))
        im.save(src)
        dst = os.path.join(tmp, "d.bmp")
        themescale.scale_bitmap(src, dst, 3)
        d = Image.open(dst)
        eq(d.size, (15, 45), "strip of 3 scaled per part")
        # Pillow ignores the alpha byte of 32-bit BMPs: read it raw
        raw = open(dst, "rb").read()
        off, w, h = (int.from_bytes(raw[10:14], "little"),
                     int.from_bytes(raw[18:22], "little"), int.from_bytes(raw[22:26], "little"))
        eq(int.from_bytes(raw[28:30], "little"), 32, "transparent bitmap saved as 32-bit")

        def alpha(x, y):            # bottom-up rows, BGRA
            return raw[off + ((h - 1 - y) * w + x) * 4 + 3]
        eq(alpha(0, 0), 0, "magenta corner is transparent")
        eq(alpha(7, 7), 255, "content opaque")


def test_fntscale_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        glyphs = []
        for code in range(32, 40):
            w = 3 + code % 4
            g = Image.new("L", (w, 9), 0)
            for x in range(w):
                g.putpixel((x, code % 9), 255)
            glyphs.append(g)
        p = os.path.join(tmp, "t.fnt")
        fntscale.write_fnt(p, 9, 7, 32, 32, glyphs)
        f = fntscale.Fnt(p)
        eq((f.height, f.ascent, f.first, f.size, f.depth), (9, 7, 32, 8, 1), "header")
        for i, code in enumerate(range(32, 40)):
            eq(f.width(code), glyphs[i].width, f"width {code}")
            eq(f.glyph(code).tobytes(), glyphs[i].tobytes(), f"pixels {code}")
        # missing glyphs fall back to the default character
        glyphs[3] = None
        fntscale.write_fnt(p, 9, 7, 32, 32, glyphs)
        f = fntscale.Fnt(p)
        check(not f.has(35), "missing glyph maps to default")
        # big fonts switch to 32-bit offsets
        big = [Image.new("L", (40, 40), 128) for _ in range(100)]
        for i, g in enumerate(big):
            g.putpixel((i % 40, 0), 255)        # make each unique (no sharing)
        fntscale.write_fnt(p, 40, 30, 0, 0, big)
        f = fntscale.Fnt(p)
        want = big[99].point(lambda v: (15 - (255 - v + 8) // 17) * 17)
        eq(f.glyph(99).tobytes(), want.tobytes(), "32-bit offset font reads back")


def test_library_helpers():
    eq(fix_path_part('A "B": C/D*E?'), "A 'B'_ C_D_E_", "fix_path_part like apps/misc.c")
    eq(f"{pf_name_hash('Rock'):08x}", f"{pf_name_hash('rock'):08x}", "hash is ASCII-case-insensitive")
    check(pf_name_hash("감마") != pf_name_hash("감바"), "hash differs for different names")


if __name__ == "__main__":
    for t in (test_themescale, test_fntscale_roundtrip, test_library_helpers):
        t()
    print(f"{'PASS' if not failures else 'FAIL'} tools unit tests: {checks} checks, {failures} failed")
    sys.exit(1 if failures else 0)
