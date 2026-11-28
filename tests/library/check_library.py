#!/usr/bin/env python3
"""Audit the music library (and Rockbox data) for what the players rely on.

FAIL = something that will visibly break on the device; WARN = worth a look.

- every album folder has 160px <album>.jpg (iPod) and <album>.240x240.jpg (Y2),
  named the way Rockbox looks them up, baseline (not progressive) JPEG
- .lrc files: UTF-8, synced, translation files actually contain translations
- every genre has a genre tile; artist photos (missing ones are listed)
- every character used in lyrics and tags exists in the theme fonts
"""
import collections
import os
import re
import subprocess
import sys
import unicodedata

import mutagen
from PIL import Image

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "library"))
sys.path.insert(0, os.path.join(REPO, "tools", "theme"))
from pfhash import pf_name_hash  # noqa: E402
from fntscale import Fnt  # noqa: E402

AUDIO = (".flac", ".mp3", ".m4a", ".ogg", ".opus")
STAMP = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")


def env():
    out = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; env"],
                         capture_output=True, text=True, check=True).stdout
    return dict(l.split("=", 1) for l in out.splitlines() if "=" in l)


def fix_path_part(s):
    return "".join("'" if c == '"' else "_" if c in '*/:<>?\\|' else c for c in s)


def is_progressive(path):
    with open(path, "rb") as f:
        data = f.read()
    return b"\xff\xc2" in data[:data.find(b"\xff\xda") if b"\xff\xda" in data else len(data)]


def main():
    E = env()
    lib, rbdata = E["MUSIC_LIBRARY"], E["RB_DATA"]
    fails, warns = collections.defaultdict(list), collections.defaultdict(list)
    chars = set()
    artists, genres = set(), set()
    albums = lrcs = tr_files = 0

    for root, dirs, files in os.walk(lib):
        dirs.sort()
        tracks = sorted(f for f in files if f.lower().endswith(AUDIO) and not f.startswith("._"))
        if not tracks:
            continue
        album_tags = set()
        for t in tracks:
            try:
                m = mutagen.File(os.path.join(root, t), easy=True) or {}
            except Exception:
                warns["unreadable tags"].append(os.path.join(root, t))
                continue
            for key in ("album", "albumartist", "artist", "title", "genre"):
                for v in m.get(key, []) or []:
                    chars.update(v)
            if m.get("album"):
                album_tags.add(m["album"][0])
            a = (m.get("albumartist") or m.get("artist") or [None])[0]
            if a:
                artists.add(a)
            for g in m.get("genre", []) or []:
                genres.add(g)
        rel = os.path.relpath(root, lib)
        if not album_tags:
            warns["album folder without album tag"].append(rel)
        for album in album_tags:
            albums += 1
            name = fix_path_part(album)
            for fname, limit, what in ((name + ".jpg", 160, "160px art (iPod)"),
                                       (name + ".240x240.jpg", 240, "240px art (Y2)")):
                p = os.path.join(root, fname)
                if not os.path.exists(p):
                    alt = [f for f in files if unicodedata.normalize("NFC", f) ==
                           unicodedata.normalize("NFC", fname)]
                    (warns if alt else fails)[f"missing {what}" +
                        (" (Unicode form differs)" if alt else "")].append(f"{rel}/{fname}")
                    continue
                try:
                    w, h = Image.open(p).size
                except Exception:
                    fails[f"unreadable {what}"].append(f"{rel}/{fname}")
                    continue
                if max(w, h) > limit:
                    fails[f"{what} larger than {limit}px"].append(f"{rel}/{fname} {w}x{h}")
                if is_progressive(p):
                    fails[f"{what} is progressive JPEG (Rockbox can't decode)"].append(f"{rel}/{fname}")
            if any(ord(c) > 127 for c in name):
                warns["non-ASCII album name (check art shows on the device)"].append(rel)

        for f in files:
            if not f.endswith(".lrc"):
                continue
            lrcs += 1
            p = os.path.join(root, f)
            raw = open(p, "rb").read()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                warns[".lrc not UTF-8 (decoded per line with the codepage)"].append(f"{rel}/{f}")
                text = raw.decode("latin-1")
            chars.update(text)
            times, pairs, prev = [], 0, None
            for line in text.splitlines():
                stamps = STAMP.findall(line)
                if not stamps:
                    continue
                times += stamps
                rest = STAMP.sub("", line).strip()
                if prev is not None and stamps == prev[0] and rest and prev[1]:
                    pairs += 1
                    prev = None
                else:
                    prev = (stamps, rest)
            if not times:
                warns[".lrc without time stamps"].append(f"{rel}/{f}")
            elif len(set(times)) == 1 and len(times) > 1:
                warns[".lrc not synced (all stamps equal; hidden on the player)"].append(f"{rel}/{f}")
            if re.search(r"^\[tr:", text, re.M):
                tr_files += 1
                if pairs == 0:
                    fails["[tr:] .lrc with no translated lines"].append(f"{rel}/{f}")

    for g in sorted(genres):
        if not os.path.exists(os.path.join(rbdata, "pictureflow", "genres", f"{pf_name_hash(g):08x}.jpg")):
            fails["genre without a genre tile"].append(g)
    missing_photos = [a for a in sorted(artists) if not os.path.exists(
        os.path.join(rbdata, "pictureflow", "artists", f"{pf_name_hash(a):08x}.jpg"))]
    for a in missing_photos:
        warns["artist without a photo (shows the placeholder)"].append(a)

    fonts = {"iPod 18-Cantarell-Regular": os.path.join(E["ADW_THEME"], ".rockbox", "fonts", "18-Cantarell-Regular.fnt"),
             "Y2 27-Cantarell-Regular": os.path.join(REPO, "themes", "y2", ".rockbox", "fonts", "27-Cantarell-Regular.fnt")}
    shown = {c for c in chars if c.isprintable() and not c.isspace() and ord(c) >= 32}
    for label, path in fonts.items():
        if not os.path.exists(path):
            warns["font not built (skipped coverage)"].append(label)
            continue
        f = Fnt(path)
        missing = sorted(c for c in shown if not f.has(ord(c)) and ord(c) <= 0xFFFF)
        for c in missing:
            warns[f"character not in {label}"].append(f"U+{ord(c):04X} {c}")

    print(f"library: {albums} albums, {lrcs} .lrc ({tr_files} with translations), "
          f"{len(artists)} artists ({len(artists) - len(missing_photos)} with photos), "
          f"{len(genres)} genres")
    for kind, items in sorted(fails.items()):
        print(f"FAIL {kind}: {len(items)}")
        for i in items[:8]:
            print(f"     {i}")
    for kind, items in sorted(warns.items()):
        print(f"WARN {kind}: {len(items)}")
        for i in items[:5]:
            print(f"     {i}")
    if not fails:
        print("PASS library checks (no failures)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
