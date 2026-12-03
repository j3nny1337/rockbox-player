#!/usr/bin/env python3
"""Copy the music library to the player's microSD (FAT32), safely and repeatably.

  card_sync.py SRC DST [--dry-run] [--delete] [--yes]

  SRC  the library, e.g. ~/Music/Library
  DST  the Music folder on the card, e.g. /Volumes/Y2MUSIC/Music

- Names FAT32 can't hold are changed on the card only (the library is never
  touched): \\ / : * ? " < > | and control characters, trailing dots/spaces.
  A track and its .lrc get the same new name, so lyrics still match.
- Names are written in Unicode NFC, the form tags use, so Rockbox finds
  <album>.jpg art for accented album names.
- Paths Rockbox can't open are shortened on the card only: Rockbox's paths
  are at most 260 bytes (MAX_PATH), and on the Y2 they start
  /storage/sdcard1/Music/. A file whose path would be longer than
  CARD_PATH_MAX loses the "Artist - Album - " before its track number, then
  as much of the end of its name as needed; its .lrc and .jpg keep matching.
- Only new or changed files are copied (size, or newer than the card copy);
  each goes to a temporary name first, so an interrupted run leaves no
  half-written tracks. Run it again to continue.
- --delete removes files on the card that are no longer in the library
  (only inside DST; asks first unless --yes).
- macOS metadata files (._*, .DS_Store) are never copied and are cleaned up.
"""
import argparse
import os
import shutil
import sys
import time
import unicodedata

SKIP_FILES = {".DS_Store", "Thumbs.db", ".localized"}
SKIP_SUFFIXES = (".csv", ".csv.bak", ".partial")
FAT_BAD = set('\\/:*?"<>|')
FAT_MTIME_SLACK = 2.0          # FAT stores times in 2-second steps
# where the Music folder is on the Y2, and the longest path Rockbox is given
# (MAX_PATH 260, less a margin): longer ones can't be listed or played
DEVICE_MUSIC = "/storage/sdcard1/Music/"
CARD_PATH_MAX = 250


def device_len(card_rel):
    return len((DEVICE_MUSIC + card_rel).encode("utf-8"))


def short_stem(dir_rel, stem, ext_len):
    """The stem shortened so dir_rel/stem + the longest sibling extension
    fits in CARD_PATH_MAX on the Y2."""
    budget = CARD_PATH_MAX - device_len(dir_rel + "/") - ext_len
    if len(stem.encode("utf-8")) <= budget:
        return stem
    # "Artist - Album - 17 - Title" -> "17 - Title": the folder says the rest
    parts = stem.split(" - ")
    for i, part in enumerate(parts[:-1]):
        if part.strip().isdigit() and i > 0:
            stem = " - ".join(parts[i:])
            break
    while len(stem.encode("utf-8")) > budget and stem:
        stem = stem[:-1]
    return stem.rstrip(" .-,") or "_"


def fat_name(name):
    """A FAT32-safe, NFC version of one path component."""
    n = unicodedata.normalize("NFC", name)
    out = []
    for i, c in enumerate(n):
        if ord(c) < 32:
            continue
        if c == ":":
            # "Album: Subtitle" -> "Album - Subtitle"; "a:b" -> "a-b"
            out.append(" -" if i + 1 < len(n) and n[i + 1] == " " else "-")
        elif c == '"':
            out.append("'")
        elif c == "?":
            continue
        elif c in FAT_BAD:
            out.append("_")
        else:
            out.append(c)
    s = "".join(out).rstrip(" .")
    return s or "_"


def wanted(path_parts):
    name = path_parts[-1]
    if name in SKIP_FILES or name.startswith("._"):
        return False
    if any(p.startswith(".") for p in path_parts):
        return False
    return not name.endswith(SKIP_SUFFIXES)


def plan(src):
    """{card relative path: library path}; raises on two names mapping to one."""
    mapping, renamed = {}, []
    for d, dirs, files in os.walk(src):
        dirs.sort()
        rel_dir = os.path.relpath(d, src)
        parts = [] if rel_dir == "." else rel_dir.split(os.sep)
        card_dir = "/".join(fat_name(p) for p in parts)
        # files sharing a stem (track, .lrc, .jpg) get one shortened stem
        longest_ext = {}
        for f in files:
            stem, ext = os.path.splitext(fat_name(f))
            longest_ext[stem] = max(longest_ext.get(stem, 0), len(ext.encode("utf-8")))
        for f in sorted(files):
            if not wanted(parts + [f]):
                continue
            stem, ext = os.path.splitext(fat_name(f))
            stem = short_stem(card_dir, stem, longest_ext[stem])
            card = (card_dir + "/" if card_dir else "") + stem + ext
            lib = os.path.join(d, f)
            key = card.casefold()          # FAT is case-insensitive
            if key in mapping:
                raise SystemExit(f"two library files would share one card name:\n  {mapping[key][1]}\n  {lib}")
            mapping[key] = (card, lib)
            if card != "/".join(unicodedata.normalize("NFC", p) for p in parts + [f]):
                renamed.append((os.path.relpath(lib, src), card))
    return {card: lib for card, lib in mapping.values()}, renamed


def needs_copy(lib, dst):
    try:
        d = os.stat(dst)
    except FileNotFoundError:
        return True
    s = os.stat(lib)
    return d.st_size != s.st_size or s.st_mtime > d.st_mtime + FAT_MTIME_SLACK


def card_files(dst):
    """The card's files, named in NFC like plan()'s: macOS can list a FAT
    card's accented/Korean names decomposed (NFD), and those are the same
    files, not extras (--delete would have removed them)."""
    out = set()
    for d, _, files in os.walk(dst):
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), dst).replace(os.sep, "/")
            out.add(unicodedata.normalize("NFC", rel))
    return out


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--delete", action="store_true")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)
    src, dst = os.path.abspath(os.path.expanduser(a.src)), os.path.abspath(os.path.expanduser(a.dst))
    if not os.path.isdir(src):
        raise SystemExit(f"no library at {src}")
    if os.path.commonpath([src, dst]) == src:
        raise SystemExit("the card folder can't be inside the library")

    mapping, renamed = plan(src)
    todo = [(c, l) for c, l in sorted(mapping.items()) if needs_copy(l, os.path.join(dst, c))]
    total = sum(os.path.getsize(l) for _, l in todo)
    print(f"library: {len(mapping)} files; to copy: {len(todo)} ({human(total)})")
    for lib, card in renamed:
        print(f"  card name differs: {lib}\n                  -> {card}")
    extra = sorted(card_files(dst) - set(mapping)) if os.path.isdir(dst) else []
    extra = [e for e in extra if not os.path.basename(e).startswith("._")]
    if extra:
        print(f"on the card but not in the library: {len(extra)}" + ("" if a.delete else " (kept; --delete removes them)"))
    if a.dry_run:
        return 0

    if os.path.isdir(os.path.dirname(dst)):
        st = shutil.disk_usage(os.path.dirname(dst))
        if total > st.free:
            raise SystemExit(f"not enough space on the card: need {human(total)}, free {human(st.free)}")

    done = 0
    t0 = time.time()
    for i, (card, lib) in enumerate(todo, 1):
        out = os.path.join(dst, card)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = out + ".partial"
        shutil.copyfile(lib, tmp)
        st = os.stat(lib)
        os.utime(tmp, (st.st_atime, st.st_mtime))
        os.replace(tmp, out)
        done += st.st_size
        if i % 50 == 0 or i == len(todo):
            rate = done / max(time.time() - t0, 0.001)
            left = (total - done) / rate if rate else 0
            print(f"  {i}/{len(todo)}  {human(done)} of {human(total)}  {human(rate)}/s  ~{left / 60:.0f} min left", flush=True)

    if a.delete and extra:
        if not a.yes:
            ans = input(f"delete {len(extra)} files from the card that aren't in the library? [y/N] ")
            if ans.strip().lower() != "y":
                extra = []
        for e in extra:
            os.remove(os.path.join(dst, e))
        for d, dirs, files in os.walk(dst, topdown=False):
            if d != dst and not os.listdir(d):
                os.rmdir(d)
        if extra:
            print(f"deleted {len(extra)} files")

    # leftovers from interrupted runs and macOS metadata
    for d, _, files in os.walk(dst):
        for f in files:
            if f.startswith("._") or f == ".DS_Store" or f.endswith(".partial"):
                os.remove(os.path.join(d, f))

    # check: every library file is on the card with the right size
    bad = [c for c, l in mapping.items()
           if not os.path.exists(os.path.join(dst, c)) or os.path.getsize(os.path.join(dst, c)) != os.path.getsize(l)]
    if bad:
        print(f"FAIL {len(bad)} files missing or the wrong size on the card, e.g. {bad[:3]}")
        return 1
    print(f"PASS card matches the library: {len(mapping)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
