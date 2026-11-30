#!/usr/bin/env python3
"""Build the small, deterministic test library used by the UI tests.

usage: make_fixtures.py OUT_DIR

OUT_DIR gets  Music/<year>/<album>/...  and  .rockbox/pictureflow/{artists,genres}/
(the same layout as the real library and device).  Audio is a generated tone
encoded to FLAC with macOS afconvert; tags with mutagen; images with Pillow.
"""
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave

from mutagen.flac import FLAC
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "library"))
from pfhash import pf_name_hash  # noqa: E402

SECONDS = 30

# Lyrics lines are far apart (0 s, 20 s) so a screenshot taken anywhere in
# the first ~19 s of playback shows the same lines.
ALBUMS = [
    dict(artist="Alpha Artist", album="First Light", genre="Rock", year="2001",
         color=(196, 64, 64), letter="A", tracks=[
             ("Opening", "[ar:Alpha Artist]\n[ti:Opening]\n"
                         "[00:00.00]The first line is here\n"
                         "[00:20.00]The second line comes later\n"
                         "[00:25.00]And then the last one\n"),
             ("Second Song", "[tr:en]\n"
                             "[00:00.00]처음 만난 날\n[00:00.00]The day we first met\n"
                             "[00:20.00]다시 만나요\n[00:20.00]Let's meet again\n"),
             ("Third", None),
         ]),
    dict(artist="Beta Band", album="Midnight Sessions", genre="Jazz", year="1999",
         color=(48, 92, 200), letter="B", tracks=[
             ("Blue Hour", "[00:00.00]This lyric line is long enough that it has to wrap onto a second row on screen\n"
                           "[00:20.00]Short one\n"),
             ("Late Train", "[00:00.00][00:10.00]Repeated chorus\n[00:20.00]Verse\n"),
         ]),
    dict(artist="감마", album="노래 모음", genre="Pop", year="2015",
         color=(48, 160, 96), letter="G", tracks=[
             ("하늘", "[tr:en]\n[00:00.00]空がきれいだね\n[00:00.00]The sky is beautiful\n"
                      "[00:20.00]ありがとう\n[00:20.00]Thank you\n"),
             ("바다", "[00:00.00][00:00.00]unsynced\n"),
         ]),
    dict(artist="Delta and the Extraordinarily Long Named Orchestra",
         album="An Album With An Exceptionally Long Title For Testing",
         genre="Rock", year="2020", color=(200, 160, 40), letter="D", tracks=[
             ("A Track Title That Is Also Far Too Long To Fit On One Line", None),
         ]),
]
ARTIST_IMAGES = ["Alpha Artist", "Beta Band", "감마"]   # Delta: no photo on purpose
GENRES = ["Rock", "Jazz", "Pop"]


def fix_path_part(s):                       # apps/misc.c fix_path_part()
    return "".join("'" if c == '"' else "_" if c in '*/:<>?\\|' else c for c in s)


def tone(path, freq):
    rate = 22050
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(rate * SECONDS):
            frames += struct.pack("<h", int(3000 * math.sin(2 * math.pi * freq * i / rate)))
        w.writeframes(bytes(frames))


def cover(color, letter, size):
    im = Image.new("RGB", (size, size), color)
    d = ImageDraw.Draw(im)
    m = size // 6
    d.rectangle([m, m, size - m, size - m], outline=(255, 255, 255), width=max(2, size // 40))
    d.text((size // 2, size // 2), letter, fill=(255, 255, 255), anchor="mm",
           font_size=size // 2)
    return im


def main(out):
    music = os.path.join(out, "Music")
    tmp = tempfile.mkdtemp()
    for ai, a in enumerate(ALBUMS):
        d = os.path.join(music, a["year"], f'{a["artist"]} - {a["album"]}')
        os.makedirs(d, exist_ok=True)
        cover(a["color"], a["letter"], 500).save(os.path.join(d, "cover.jpg"), quality=90)
        name = fix_path_part(a["album"])
        cover(a["color"], a["letter"], 160).save(os.path.join(d, name + ".jpg"), quality=88)
        cover(a["color"], a["letter"], 240).save(os.path.join(d, name + ".240x240.jpg"), quality=88)
        for ti, (title, lrc) in enumerate(a["tracks"], 1):
            base = f"{ti:02d} {fix_path_part(title)}"
            wav = os.path.join(tmp, f"{ai}_{ti}.wav")
            tone(wav, 220 * (ai + 1) + 40 * ti)
            flac = os.path.join(d, base + ".flac")
            subprocess.run(["afconvert", "-f", "flac", "-d", "flac", wav, flac], check=True)
            f = FLAC(flac)
            f["title"] = title
            f["artist"] = a["artist"]
            f["albumartist"] = a["artist"]
            f["album"] = a["album"]
            f["genre"] = a["genre"]
            f["date"] = a["year"]
            f["tracknumber"] = str(ti)
            f["discnumber"] = "1"
            f.save()
            if lrc:
                with open(os.path.join(d, base + ".lrc"), "w", encoding="utf-8") as fh:
                    fh.write(lrc)
    for kind, names in (("artists", ARTIST_IMAGES), ("genres", GENRES)):
        pdir = os.path.join(out, ".rockbox", "pictureflow", kind)
        os.makedirs(pdir, exist_ok=True)
        for i, n in enumerate(names):
            img = cover((90 + 50 * i, 70, 120), n[0], 160)
            img.save(os.path.join(pdir, f"{pf_name_hash(n):08x}.jpg"), quality=88)
    print(f"fixtures in {out}")


def noise_wav(path, seconds, rate=48000):
    """24-bit stereo noise: FLAC can't compress it, so the file is big."""
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(rate)
        w.writeframes(os.urandom(rate * seconds * 2 * 3))


def transition_fixtures(out):
    """One album for the track-transition test: a track bigger than the Y2's
    old 7.25 MB memory, then a short interlude, then a closing track (the
    shape of Tinashe's Popstar, tracks 11-13, where playback stalled)."""
    d = os.path.join(out, "Music", "2026", "Epsilon - Transitions")
    os.makedirs(d, exist_ok=True)
    tmp = tempfile.mkdtemp()
    cover((120, 60, 160), "E", 500).save(os.path.join(d, "cover.jpg"), quality=90)
    cover((120, 60, 160), "E", 160).save(os.path.join(d, "Transitions.jpg"), quality=88)
    cover((120, 60, 160), "E", 240).save(os.path.join(d, "Transitions.240x240.jpg"), quality=88)
    for ti, (title, seconds) in enumerate((("Long One", 40), ("Interlude", 3), ("Closer", 8)), 1):
        wav = os.path.join(tmp, f"{ti}.wav")
        noise_wav(wav, seconds)
        flac = os.path.join(d, f"{ti:02d} {title}.flac")
        subprocess.run(["afconvert", "-f", "flac", "-d", "flac", wav, flac], check=True)
        f = FLAC(flac)
        for k, v in (("title", title), ("artist", "Epsilon"), ("albumartist", "Epsilon"),
                     ("album", "Transitions"), ("genre", "Rock"), ("date", "2026"),
                     ("tracknumber", str(ti)), ("discnumber", "1")):
            f[k] = v
        f.save()
    os.makedirs(os.path.join(out, ".rockbox", "pictureflow"), exist_ok=True)
    print(f"transition fixtures in {out}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--transition"]:
        transition_fixtures(sys.argv[2])
    else:
        main(sys.argv[1])
