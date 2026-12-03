#!/usr/bin/env python3
"""Unit tests for the theme scaler, the font scaler, the library helpers and
the Y2 firmware tools (sparse images, resource zip patching)."""
import os
import sys
import tempfile

from PIL import Image

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "theme"))
sys.path.insert(0, os.path.join(REPO, "tools", "library"))
sys.path.insert(0, os.path.join(REPO, "tests", "fixtures"))
sys.path.insert(0, os.path.join(REPO, "tools", "y2fw"))
sys.path.insert(0, os.path.join(REPO, "tools", "y2"))

import themescale  # noqa: E402
import fntscale  # noqa: E402
from pfhash import pf_name_hash  # noqa: E402
from make_fixtures import fix_path_part  # noqa: E402
import sparse  # noqa: E402
from make_rom import patch_zip  # noqa: E402
import card_sync  # noqa: E402
import device_config  # noqa: E402
import check_runtime  # noqa: E402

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


def write_sparse(path, bs, chunks):
    """chunks: list of ("raw", [block bytes...]) | ("fill", word, n) | ("dc", n)"""
    total = sum(len(c[1]) if c[0] == "raw" else c[-1] for c in chunks)
    with open(path, "wb") as f:
        f.write(sparse.HDR.pack(sparse.MAGIC, 1, 0, sparse.HDR.size, sparse.CHK.size, bs, total, len(chunks), 0))
        for c in chunks:
            if c[0] == "raw":
                f.write(sparse.CHK.pack(sparse.RAW, 0, len(c[1]), sparse.CHK.size + bs * len(c[1])))
                f.write(b"".join(c[1]))
            elif c[0] == "fill":
                f.write(sparse.CHK.pack(sparse.FILL, 0, c[2], sparse.CHK.size + 4) + c[1])
            else:
                f.write(sparse.CHK.pack(sparse.DONT_CARE, 0, c[1], sparse.CHK.size))


def test_sparse():
    bs = 4096
    blk = lambda b: bytes([b]) * bs  # noqa: E731
    with tempfile.TemporaryDirectory() as d:
        img, raw, out, back = (os.path.join(d, n) for n in ("a.img", "a.raw", "b.img", "b.raw"))
        write_sparse(img, bs, [("raw", [blk(1), blk(2)]), ("fill", b"\xaa\xbb\xcc\xdd", 2),
                               ("dc", 3), ("raw", [bytes(bs)]), ("dc", 1)])
        dc = sparse.unsparse(img, raw)
        data = open(raw, "rb").read()
        eq(len(data), 9 * bs, "unsparse size = total blocks")
        eq(dc, [(4, 3), (8, 1)], "DONT_CARE runs reported")
        eq(data[:bs], blk(1), "RAW block")
        eq(data[2 * bs:3 * bs], b"\xaa\xbb\xcc\xdd" * (bs // 4), "FILL block")
        eq(data[4 * bs:7 * bs], bytes(3 * bs), "DONT_CARE reads as zeros")
        sparse.sparse(raw, out, img)
        sparse.unsparse(out, back)
        eq(open(back, "rb").read(), data, "sparse -> unsparse round trip")
        kinds = [t for t, *_ in sparse.chunks(out)]
        check(sparse.DONT_CARE in kinds, "unchanged empty regions stay DONT_CARE")
        # change a block inside a DONT_CARE region: it must now be written
        with open(raw, "r+b") as f:
            f.seek(5 * bs)
            f.write(bytes(range(256)) * (bs // 256))
        sparse.sparse(raw, out, img)
        cover = {}
        for t, first, n, _ in sparse.chunks(out):
            for b in range(first, first + n):
                cover[b] = t
        eq(cover[5], sparse.RAW, "changed block in a DONT_CARE region is written")
        eq(cover[4], sparse.DONT_CARE, "untouched zero block in a DONT_CARE region stays skipped")
        eq(cover[7], sparse.FILL, "zero block outside DONT_CARE is written (FILL), never skipped")
        sparse.unsparse(out, back)
        eq(open(back, "rb").read()[5 * bs:6 * bs], bytes(range(256)) * (bs // 256), "changed block reads back")


def test_patch_zip():
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data, comp in ((".rockbox/", b"", zipfile.ZIP_STORED), (".rockbox/a.rock", b"old", zipfile.ZIP_DEFLATED),
                                 (".rockbox/b.txt", b"keep", zipfile.ZIP_STORED)):
            i = zipfile.ZipInfo(name, (2026, 8, 22, 6, 0, 0))
            i.compress_type, i.external_attr = comp, (0o40777 if name.endswith("/") else 0o100644) << 16
            z.writestr(i, data)
    new = zipfile.ZipFile(io.BytesIO(patch_zip(buf.getvalue(), {".rockbox/a.rock": b"new"})))
    old = zipfile.ZipFile(buf)
    eq([i.filename for i in new.infolist()], [i.filename for i in old.infolist()], "entry order kept")
    eq(new.read(".rockbox/a.rock"), b"new", "replaced entry")
    eq(new.read(".rockbox/b.txt"), b"keep", "other entries untouched")
    eq([(i.date_time, i.compress_type, i.external_attr) for i in new.infolist()],
       [(i.date_time, i.compress_type, i.external_attr) for i in old.infolist()], "dates, compression, modes kept")


def test_patch_zip_add():
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo(".rockbox/a.rock", (2026, 8, 22, 6, 0, 0)), b"a")
    out = zipfile.ZipFile(io.BytesIO(patch_zip(buf.getvalue(), {}, {".rockbox/config.cfg": b"x: y\n"})))
    eq(out.namelist(), [".rockbox/a.rock", ".rockbox/config.cfg"], "added entries go after the official ones")
    eq(out.read(".rockbox/config.cfg"), b"x: y\n", "added entry content")
    eq(oct(out.getinfo(".rockbox/config.cfg").external_attr >> 16), "0o100644", "added entry mode 0644")
    try:
        patch_zip(buf.getvalue(), {}, {".rockbox/a.rock": b"b"})
        check(False, "adding a name the zip has is refused")
    except ValueError:
        check(True, "adding a name the zip has is refused")


def test_card_names():
    f = card_sync.fat_name
    eq(f("Danger Days: The True Lives"), "Danger Days - The True Lives", "colon + space -> ' -'")
    eq(f("a:b"), "a-b", "bare colon -> '-'")
    eq(f('I\'m Not "Supposed" To'), "I'm Not 'Supposed' To", "double quotes -> single")
    eq(f("Who the Hell Are You?.flac"), "Who the Hell Are You.flac", "question mark dropped")
    eq(f("(2016) untitled unmastered."), "(2016) untitled unmastered", "trailing dot dropped")
    eq(f("a*b<c>d|e\\f"), "a_b_c_d_e_f", "other FAT-illegal characters -> _")
    eq(f("Cafe\u0301"), "Caf\u00e9", "decomposed accents -> NFC")
    eq(f("Mandolin  Guitar"), "Mandolin  Guitar", "double spaces are legal and kept")
    eq(f("..."), "_", "nothing left -> _")


def test_card_sync():
    import io
    import contextlib
    with tempfile.TemporaryDirectory() as d:
        lib, dst = os.path.join(d, "lib"), os.path.join(d, "card", "Music")
        alb = os.path.join(lib, "2012", "Album: Part 2")
        os.makedirs(alb)
        for n, data in (("01 Why?.flac", b"x" * 100), ("01 Why?.lrc", b"[00:01.00]hi"), ("cover.jpg", b"j"),
                        ("._01 Why?.flac", b"junk"), (".DS_Store", b"junk")):
            open(os.path.join(alb, n), "wb").write(data)
        open(os.path.join(lib, "_moved.csv"), "w").write("x")
        quiet = lambda *a: contextlib.redirect_stdout(io.StringIO())  # noqa: E731
        with quiet():
            rc = card_sync.main([lib, dst])
        eq(rc, 0, "sync succeeds")
        got = sorted(os.path.relpath(os.path.join(r, f), dst) for r, _, fs in os.walk(dst) for f in fs)
        eq(got, ["2012/Album - Part 2/01 Why.flac", "2012/Album - Part 2/01 Why.lrc", "2012/Album - Part 2/cover.jpg"],
           "card has safe names, track and .lrc still match, no metadata or csv files")
        mapping, _ = card_sync.plan(lib)
        todo = [c for c, l in mapping.items() if card_sync.needs_copy(l, os.path.join(dst, c))]
        eq(todo, [], "a second run has nothing to copy")
        # an interrupted run leaves a .partial; the next run removes it
        open(os.path.join(dst, "2012", "Album - Part 2", "02 x.flac.partial"), "w").write("half")
        os.remove(os.path.join(alb, "cover.jpg"))
        with quiet():
            card_sync.main([lib, dst, "--delete", "--yes"])
        got = sorted(f for _, _, fs in os.walk(dst) for f in fs)
        eq(got, ["01 Why.flac", "01 Why.lrc"], "--delete removes what left the library; .partial cleaned up")
        # a card name listed decomposed (NFD, as macOS can for FAT) is the
        # same file: not "extra", and --delete keeps it
        import unicodedata
        nfc = "2012/Album - Part 2/Estaci\u00f3n.flac"
        open(os.path.join(alb, "Estaci\u00f3n.flac"), "w").write("e")
        nfd = os.path.join(dst, unicodedata.normalize("NFD", nfc))
        open(nfd, "w").write("e")
        eq(nfc in card_sync.card_files(dst), True, "card names compared in NFC")
        with quiet():
            card_sync.main([lib, dst, "--delete", "--yes"])
        eq(len([f for _, _, fs in os.walk(dst) for f in fs if "Estaci" in f]), 1,
           "--delete keeps a card file whose name is listed in NFD")
        os.remove(os.path.join(alb, "Estaci\u00f3n.flac"))
        # two library names that collide on FAT (case-insensitive) are refused
        open(os.path.join(alb, "01 WHY.flac"), "w").write("y")
        try:
            card_sync.plan(lib)
            check(False, "case-insensitive collision refused")
        except SystemExit:
            check(True, "case-insensitive collision refused")


def test_card_sync_long_paths():
    """A track whose path on the Y2 would pass Rockbox's 260-byte MAX_PATH
    (Three Cheers for Sweet Revenge's track 17: 271 bytes; the cover flow
    showed no tracks and asked to update the database) is shortened on the
    card, with its .lrc and .jpg; short names stay as they are."""
    with tempfile.TemporaryDirectory() as d:
        alb = os.path.join(d, "2004", "Three Cheers for Sweet Revenge (Deluxe Edition) [2025] [093624838876]")
        os.makedirs(alb)
        long = ("My Chemical Romance - Three Cheers for Sweet Revenge (Deluxe Edition) - 17 - You Know What "
                "They Do to Guys Like Us in Prison - Live for BBC Radio 1's The Lock Up , 2005")
        for ext in (".flac", ".lrc", ".jpg"):
            open(os.path.join(alb, long + ext), "w").write("x")
        open(os.path.join(alb, "01 - Helena.flac"), "w").write("x")
        mapping, renamed = card_sync.plan(d)
        names = sorted(c.rsplit("/", 1)[1] for c in mapping)
        short = "17 - You Know What They Do to Guys Like Us in Prison - Live for BBC Radio 1's The Lock Up , 2005"
        eq(names, ["01 - Helena.flac", short + ".flac", short + ".jpg", short + ".lrc"],
           "artist/album prefix dropped; track, lyrics and art keep one name")
        check(all(card_sync.device_len(c) <= card_sync.CARD_PATH_MAX for c in mapping),
              "every Y2 path within CARD_PATH_MAX")
        eq(len(renamed), 3, "the three long files are reported as renamed")
        # no track number to cut at: the end of the name goes
        deep = os.path.join(d, "x" * 120)
        os.makedirs(deep)
        open(os.path.join(deep, "y" * 150 + ".flac"), "w").write("x")
        mapping, _ = card_sync.plan(d)
        check(all(card_sync.device_len(c) <= card_sync.CARD_PATH_MAX for c in mapping),
              "a name without a track number is cut to fit")


def test_device_config():
    import subprocess
    tree = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; print -r -- $Y2_TREE"],
                          capture_output=True, text=True).stdout.strip()
    if not os.path.isdir(tree):
        print("  (skipped device config: no Y2 tree)")
        return
    text = device_config.build(tree, os.path.join(REPO, "config", "y2.cfg"))
    cfg = device_config.parse(text.splitlines())
    check(device_config.GENERATED_MARK not in text, "V2.5 won't overwrite the shipped config")
    eq(cfg.get("tagcache_autoupdate"), "off", "database auto update off (it crashed Rockbox on the Y2)")
    eq(cfg.get("wps"), "/.rockbox/wps/adwaitapod_dark_simplified.wps", "theme from config/y2.cfg")
    check("/storage/sdcard1/Music" in cfg.get("database scan paths", ""), "scans the card's Music folder")
    check("root menu order" not in cfg and "list padding" not in cfg, "no V2.5 visual defaults (untested look)")
    known = device_config.setting_names(tree)
    eq([k for k in cfg if k not in known], [], "every setting name exists in settings_list.c")


def _libmisc(files):
    import io
    import zipfile
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def test_check_runtime():
    """The device model catches paths that work in the simulator but not on the Y2."""
    share = "/data/data/org.rockbox/app_rockbox/rockbox"
    m = {"extract_dir": "/storage/sdcard0/.rockbox", "extract_sd_dir": "/storage/sdcard0/.rockbox",
         "viewers_src": "/storage/sdcard0/.rockbox/rocks/viewers", "viewers_dst": share + "/rocks/viewers",
         "user_dir": "/sdcard/.rockbox", "share": share, "library": "/data/data/org.rockbox/app_rockbox",
         "binary": "/data/data/org.rockbox/lib", "rockbox_dir": "/.rockbox", "marker": "m.txt",
         "config_mark": "# y2 config version: ", "shortcuts_mark": "# y2 shortcuts version: ",
         "required": ["rocks/demos/pictureflow.rock"]}
    skin = "%xl(A,a.bmp,0,0)\n%Fl(2,f.fnt,1)\n%X(back.bmp)\n"
    good = {
        ".rockbox/rocks/demos/pictureflow.rock": b"\0/.rockbox/pictureflow/%s/%08x.jpg\0",
        ".rockbox/rocks/viewers/view_text.rock": b"",
        ".rockbox/pictureflow/artists/0000abcd.jpg": b"",
        ".rockbox/config.cfg": b"wps: /.rockbox/wps/t.wps\nfont: /.rockbox/fonts/f.fnt\n"
                               b"start directory: /storage/sdcard1/Music/\n",
        ".rockbox/wps/t.wps": skin.encode(),
        ".rockbox/wps/t/a.bmp": b"", ".rockbox/wps/t/back.bmp": b"",
        ".rockbox/fonts/f.fnt": b"",
    }
    libs = ["librockbox.so", "libmisc.so", "libmp3.so"]

    def run(core_paths, files=good, base_paths=(), base_files=good):
        core = b"\0".join(p.encode() for p in core_paths)
        ours, z, names = check_runtime.analyse(m, libs, core, _libmisc(files))
        base, _, _ = check_runtime.analyse(m, libs, b"\0".join(p.encode() for p in base_paths), _libmisc(base_files))
        return check_runtime.report(ours, base, check_runtime.app_checks(m, z, names)), ours

    # v1.1's bug: the core opened PictureFlow from the app's data dir; V2.5 unpacks it to /sdcard
    (fails, _), _ = run([share + "/rocks/demos/pictureflow.rock"])
    check(any("pictureflow.rock" in f and "not on the player" in f for f in fails), "v1.1 cover-flow path fails")
    (fails, _), ours = run(["/.rockbox/rocks/demos/pictureflow.rock"])
    eq(fails, [], "fixed cover-flow path passes")
    eq(ours["/.rockbox/rocks/demos/pictureflow.rock"][0], "ok", "/.rockbox maps to /sdcard/.rockbox")
    eq(ours["/.rockbox/pictureflow"][0], "ok", "run-time image folder (%s/%08x.jpg) found")
    eq(ours["/.rockbox/wps/t/a.bmp"][0], "ok", "skin image found next to the skin")
    check("/storage/sdcard1/Music" not in ours, "card paths aren't firmware resources")
    # the same gap in the official package is upstream behaviour: listed, not failed
    (fails, known), _ = run([share + "/rocks/apps/x.rock"], base_paths=[share + "/rocks/apps/x.rock"])
    eq(fails, [], "upstream gap doesn't fail")
    eq([k[0] for k in known], [share + "/rocks/apps/x.rock"], "upstream gap listed")
    # viewers reach the app data dir only on the second boot (the copy runs before the unzip)
    (fails, _), ours = run([share + "/rocks/viewers/view_text.rock"])
    eq(ours[share + "/rocks/viewers/view_text.rock"][0], "second boot", "viewer copy modelled")
    check(any("second boot" in f for f in fails), "new second-boot-only path fails")
    # codecs/plugins under the binary path fall back to /system/lib
    (fails, _), _ = run(["/data/data/org.rockbox/lib/libmp3.so"])
    eq(fails, [], "binary path falls back to /system/lib")
    # things the skin and config.cfg load
    broken = dict(good)
    del broken[".rockbox/wps/t/a.bmp"]
    (fails, _), _ = run([], broken)
    check(any("/.rockbox/wps/t/a.bmp" in f for f in fails), "missing skin image fails")
    broken = {k: v for k, v in good.items() if not k.startswith(".rockbox/pictureflow/")}
    (fails, _), _ = run([], broken)
    check(any("/.rockbox/pictureflow" in f for f in fails), "missing cover-flow image folder fails")
    broken = dict(good)
    del broken[".rockbox/fonts/f.fnt"]
    (fails, _), _ = run([], broken)
    check(any("f.fnt" in f for f in fails), "missing font fails")
    # the app's own rules for libmisc.so
    broken = {k: v for k, v in good.items() if k != ".rockbox/rocks/demos/pictureflow.rock"}
    (fails, _), _ = run([], broken)
    check(any("every boot" in f for f in fails), "missing required file (re-unpack every boot) fails")
    broken = dict(good)
    broken[".rockbox/config.cfg"] = b"# y2 config version: 27\n" + good[".rockbox/config.cfg"]
    (fails, _), _ = run([], broken)
    check(any("would replace it" in f for f in fails), "config.cfg the app would overwrite fails")
    broken = dict(good)
    broken[".rockbox/config.cfg"] = good[".rockbox/config.cfg"] + b"tagcache_autoupdate: on\n"
    (fails, _), _ = run([], broken)
    check(any("auto update" in f for f in fails), "config.cfg with database auto update on fails")

    # the model read from the real V2.5 source matches what the tests above assume
    import subprocess
    tree = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; print -r -- $Y2_TREE"],
                          capture_output=True, text=True).stdout.strip()
    if not os.path.exists(os.path.join(tree, "build-android", "autoconf.h")):
        print("  (skipped device model: no Y2 device build)")
        return
    real = check_runtime.read_model(tree)
    for k in ("extract_dir", "viewers_dst", "user_dir", "share", "binary", "rockbox_dir",
              "config_mark", "shortcuts_mark"):
        eq(real[k], m[k], f"V2.5 model: {k}")
    check("rocks/demos/pictureflow.rock" in real["required"], "V2.5 model: required files read")


def test_y2_settings_merge():
    import y2
    want = {"tagcache_autoupdate": "off", "list order": "ascending", "wps": "/.rockbox/wps/a.wps"}
    old = "# .cfg file created by rockbox\r\n\r\nvolume: -39\r\ntagcache_autoupdate: on\r\nwps: /.rockbox/wps/a.wps\r\n"
    new, changed = y2.merge_settings(old, want)
    eq(changed, {"tagcache_autoupdate": ("on", "off"), "list order": (None, "ascending")}, "only our changed settings")
    check("volume: -39\r\n" in new, "the player's own settings kept")
    check(new.count("\r\n") == new.count("\n"), "line endings kept")
    check(new.index("tagcache_autoupdate: off") < new.index("wps:"), "changed in place, order kept")
    eq(y2.merge_settings(new, want)[1], {}, "second run changes nothing")
    eq(y2.merge_settings("show icons: on\n", {"show icons": "on", "ui viewport": "-"})[1], {},
       "a setting Rockbox dropped because it's at its default isn't missing")
    real = y2.managed_settings()
    eq(real.get("tagcache_autoupdate"), "off", "managed: auto update off")
    eq(real.get("list order"), "ascending", "managed: list order ascending (Y2 has no scroll wheel flag)")
    check("volume" not in real, "managed settings leave volume alone")


def test_y2_update_resources():
    import y2
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "rocks", "demos"))
        open(os.path.join(d, "rocks", "demos", "pictureflow.rock"), "wb").write(b"old")
        open(os.path.join(d, "same.txt"), "wb").write(b"same")
        open(os.path.join(d, "config.cfg"), "wb").write(b"volume: -10\n")
        files = {".rockbox/rocks/demos/pictureflow.rock": b"new", ".rockbox/same.txt": b"same",
                 ".rockbox/config.cfg": b"volume: 0\n", ".rockbox/fonts/new.fnt": b"f",
                 ".rockbox/y2_resource_version.txt": b"29"}
        eq([r for r, _ in y2.resource_changes(files, d)], ["fonts/new.fnt", "rocks/demos/pictureflow.rock"],
           "update copies changed and missing files, never config.cfg or the marker")
    eq(y2.merge_settings("auto wps: 0\n", y2.PICTUREFLOW_SETTINGS)[1], {"auto wps": ("0", "2")},
       "update sets PictureFlow's picked track -> Now Playing")


def test_y2_theme_no_scroll_hint():
    """The home screen doesn't draw the lockscreen's scroll hint (it flashed
    up on the Y2 at every select or play/pause)."""
    sbs = open(os.path.join(REPO, "themes", "y2", ".rockbox", "wps", "adwaitapod_dark_simplified.sbs"),
               encoding="utf-8").read()
    check("%Vd(ScrollReminder)" not in sbs, "Y2 home screen: no Scroll to Start hint")


def test_battery_percentage():
    """Battery shown as a percentage (status bar, Now Playing, lockscreen) on
    both themes; the icons it replaced are gone from those spots."""
    import re
    for dev in ("ipod", "y2"):
        base = os.path.join(REPO, "themes", dev) if dev == "ipod" else \
            os.path.join(REPO, "themes", "y2", ".rockbox", "wps")
        for ext, views in (("sbs", ("StatusBar", "Lockscreen")), ("wps", ("Player", "Lockscreen"))):
            text = open(os.path.join(base, f"adwaitapod_dark_simplified.{ext}"), encoding="utf-8").read()
            for v in views:
                lines = [l for l in text.splitlines() if l.startswith(f"%Vl({v},")]
                check(any(l.endswith("%bl%%") for l in lines), f"{dev} {ext} {v}: battery percentage")
                check(not any("%xd(BatteryIcon,%bl)" in l for l in lines), f"{dev} {ext} {v}: no battery icon")
    cfg = open(os.path.join(REPO, "config", "ipod.cfg"), encoding="utf-8").read()
    check(re.search(r"^context_wps: [^\n]*View Album,", cfg, re.M) is not None,
          "iPod Now Playing menu has View Album")


def test_y2_fm_radio():
    """Rockbox's own FM radio on the Y2: the driver uses MediaTek's ioctl
    numbers, the package gives Rockbox /dev/fm and US de-emphasis, the
    settings and theme name the FM screen, and its big font has a '.'."""
    import re
    import subprocess
    sys.path.insert(0, os.path.join(REPO, "tools", "y2fw"))
    import make_rom
    tree = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; print -r -- $Y2_TREE"],
                          capture_output=True, text=True).stdout.strip()
    if os.path.isdir(tree):
        drv = open(os.path.join(tree, "firmware/target/hosted/android/radio-android.c"), encoding="utf-8").read()
        # the request codes compiled into the firmware's libfmmt6627.so
        for name, nr in (("POWERUP", 0), ("POWERDOWN", 1), ("TUNE", 2), ("MUTE", 6), ("GETRSSI", 7),
                         ("GETMONOSTEREO", 13), ("ANA_SWITCH", 30), ("SETMONOSTEREO", 37)):
            check(re.search(rf"#define FM_IOCTL_{name}\s+FM_IOC\({nr}\)", drv) is not None,
                  f"FM ioctl {name} = _IOWR(0xf5, {nr})")
        check("#define FM_IOC(nr)            (0xC004F500u | (nr))" in drv, "FM ioctl base 0xC004F500")
        check('"MEDIATEK://MEDIAPLAYER_PLAYERTYPE_FM"' in drv, "FM audio through MediaTek's FM player")
        cfg = open(os.path.join(tree, "firmware/export/config/android.h"), encoding="utf-8").read()
        check("#define CONFIG_TUNER MT6627" in cfg, "Y2 config has the tuner")
        km = open(os.path.join(tree, "apps/keymaps/keymap-android.c"), encoding="utf-8").read()
        radio = km[km.index("button_context_radio[]"):km.index("}; /* button_context_radio */")]
        # the Y2's buttons (its touch-key device): wheel DPAD_UP/DOWN, Prev/Next DPAD_LEFT/RIGHT
        check("ACTION_STD_NEXTREPEAT,   BUTTON_DPAD_DOWN|BUTTON_REL" in radio, "radio: a wheel click seeks")
        check("ACTION_FM_NEXT_PRESET,   BUTTON_DPAD_RIGHT|BUTTON_REL,      BUTTON_DPAD_RIGHT" in radio,
              "radio: Next goes to the next favourite")
        check("ACTION_STD_NEXT,         BUTTON_DPAD_RIGHT|BUTTON_REPEAT" in radio, "radio: held Next tunes in steps")
        check("#define TUNED_RSSI      (-80)" in drv and "bool peak = rssi >= lo && rssi >= hi;" in drv,
              "seek stops at -80 dBm peaks (measured: stations -43..-68, noise -85..-99)")
        check('"setWakeMode"' in drv, "the FM player holds a wake lock (keeps playing with the screen off)")
    xml = make_rom.FM_PERMISSIONS.decode()
    # a built-in permission (from platform.xml): a group added to one of the
    # framework's other permissions is dropped from the second boot on
    check('name="android.permission.BLUETOOTH"' in xml and 'gid="media"' in xml,
          "package: BLUETOOTH holders (Rockbox, built-in apps) get the media group for /dev/fm")
    eq((make_rom.FM_DEEMPHASIS_50, make_rom.FM_DEEMPHASIS_75),
       ("FM_RX_DEEMPHASIS_MT6627 = 0", "FM_RX_DEEMPHASIS_MT6627 = 1"), "package: 75 us de-emphasis (US)")
    y2cfg = open(os.path.join(REPO, "config", "y2.cfg"), encoding="utf-8").read()
    check("fms: /.rockbox/wps/adwaitapod_dark_simplified.fms" in y2cfg, "Y2 settings use the FM screen")
    check("fm_region: us" in y2cfg, "Y2 FM region: US (87.9-107.9, 200 kHz)")
    fms = os.path.join(REPO, "themes", "y2", ".rockbox", "wps", "adwaitapod_dark_simplified.fms")
    check(os.path.exists(fms) and "%tf" in open(fms, encoding="utf-8").read(), "Y2 theme has the FM screen")
    fnt = os.path.join(REPO, "themes", "y2", ".rockbox", "fonts", "99-Cantarell-Light.fnt")
    if os.path.exists(fnt):
        sys.path.insert(0, os.path.join(REPO, "tools", "theme"))
        import fntscale
        f = fntscale.Fnt(fnt)
        check(f.has(ord(".")) and f.glyph(ord(".")).getbbox() is not None,
              "FM frequency font draws a '.'")


def test_y2_memory():
    """The Y2 build has 64 MB (8 MB, then 32 MB, stalled playback between big tracks), and
    its plugin API version marks plugins built for the 8 MB core as stale."""
    import re
    import subprocess
    tree = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; print -r -- $Y2_TREE"],
                          capture_output=True, text=True).stdout.strip()
    if not os.path.isdir(tree):
        print("  (skipped Y2 memory: no Y2 tree)")
        return
    misc = open(os.path.join(tree, "apps", "misc.c"), encoding="utf-8").read()
    check("android_volume_steps(global_status.volume" in misc,
          "Y2 volume buttons move whole Android stream steps")
    ext = open(os.path.join(tree, "firmware", "target", "hosted", "android", "external-apps-android.c"),
               encoding="utf-8").read()
    check('"com.mediatek.FMRadio.FMRadioActivity"' in ext and "start_activity(env_ptr" in ext,
          "Y2 FM radio starts MediaTek's FM app itself (the stock FM screen isn't exported)")
    conf = open(os.path.join(tree, "tools", "configure"), encoding="utf-8", errors="replace").read()
    block = conf[conf.index("   201|android)"):]
    block = block[:block.index(";;")]
    eq(re.search(r"memory=(\d+)", block).group(1), "64", "Y2 target memory in tools/configure")
    for b in ("build-sim",):      # build-android is reconfigured by every device build
        mk = os.path.join(tree, b, "Makefile")
        if os.path.exists(mk):
            eq(re.search(r"^export MEMORYSIZE=(\d+)", open(mk).read(), re.M).group(1), "64",
               f"{b} configured with 64 MB (rerun configure)")
    api = int(re.search(r"#define PLUGIN_API_VERSION (\d+)",
                        open(os.path.join(tree, "apps", "plugin.h")).read()).group(1))
    check(api >= 278, f"plugin API {api} >= 278 (8/32 MB, pre-FM-radio, pre-microphone and pre-keep-screen-on plugins refused, not crashing)")


if __name__ == "__main__":
    for t in (test_themescale, test_fntscale_roundtrip, test_library_helpers, test_sparse, test_patch_zip,
              test_patch_zip_add, test_card_names, test_card_sync, test_card_sync_long_paths, test_device_config, test_check_runtime,
              test_y2_settings_merge, test_y2_update_resources,
              test_y2_theme_no_scroll_hint, test_battery_percentage, test_y2_fm_radio, test_y2_memory):
        t()
    print(f"{'PASS' if not failures else 'FAIL'} tools unit tests: {checks} checks, {failures} failed")
    sys.exit(1 if failures else 0)
