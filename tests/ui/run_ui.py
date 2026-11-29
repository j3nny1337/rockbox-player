#!/usr/bin/env python3
"""UI tests for the iPod and Y2 builds, run headless against the fixture library.

usage: run_ui.py [--device ipod|y2] [--only NAME[,NAME]] [--update] [--keep] [--no-setup]

Each scenario starts the simulator from the same state, presses buttons and
compares screenshots with the reviewed references in tests/ui/golden/<device>/.
Regions that change by themselves (clock, battery, elapsed time) are masked.
--update writes new references instead (review them before committing).
Failures leave actual/expected/diff images in tests/.work/ui-failures/.
"""
import argparse
import os
import shutil
import sys
import time

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simctl import REPO, WORK, Sim  # noqa: E402

GOLDEN = os.path.join(REPO, "tests", "ui", "golden")
FAILDIR = os.path.join(WORK, "ui-failures")

# A pixel "differs" if any channel moves by more than PIXEL_TOL; a shot fails
# if more than SHOT_TOL of the unmasked pixels differ.
PIXEL_TOL = 40
SHOT_TOL = 0.004

# Regions (x0, y0, x1, y1) that legitimately change between runs.
MASKS = {
    "ipod": {
        "battery": (288, 0, 320, 24),
        "home_clock": [(80, 0, 240, 24), (184, 26, 320, 116)],
        "wps_time": [(0, 196, 320, 240)],
        "pf_text": [(0, 176, 320, 240)],          # long names scroll
    },
    "y2": {
        "battery": (432, 0, 480, 36),
        "home_clock": [(120, 0, 360, 36), (276, 40, 480, 176)],
        "wps_time": [(0, 294, 480, 360)],
        "pf_text": [(0, 264, 480, 360)],
    },
}


def lyrics_on(sim):
    """Toggle the lyrics page: iPod hotkey (Select+Play); Y2 context menu, 1st item."""
    if sim.device == "ipod":
        sim.press("lyrics", wait=1200)
    else:
        sim.press("wps_context", "w800", "select", wait=1200)


# The Y2's PictureFlow loads neighbouring covers lazily: give it time.
COVERS = 5000


def to_album(sim, n_down):
    """Home > Albums cover flow, then n_down covers along."""
    sim.press("select", "w5000", *(["down"] * n_down), wait=COVERS)


def play_from_tracklist(sim, n_down=0):
    """On a cover: flip it, pick a track, play, go to Now Playing."""
    sim.press("select", "w2500", *(["down"] * n_down), "select", wait=2500)
    sim.press("back", "w2500", "back", wait=1500)      # cover flow -> home
    sim.press(*(["down"] * 5), "select", wait=2500)     # Now Playing


def fresh_player(sim):
    """A new player: no database and no cover-flow caches, auto update on. The
    first build must start and commit by itself, without a restart."""
    sim.stop()
    rb = os.path.join(sim.root, ".rockbox")
    for d, _, fs in os.walk(rb):
        for f in fs:
            if f.startswith("database") and f.endswith(".tcd") or \
               f.endswith(".pfraw") or f.startswith("pictureflow_") and f.endswith(".idx"):
                os.remove(os.path.join(d, f))
    with open(os.path.join(rb, "config.cfg"), "a") as cfg:
        cfg.write("\ntagcache_autoupdate: on\n")
    sim.start()
    idx = os.path.join(rb, "database_idx.tcd")
    deadline = time.time() + 60
    while time.time() < deadline and not os.path.exists(idx):
        time.sleep(0.5)
    sim.first_build_ok = os.path.exists(idx) and not os.path.exists(
        os.path.join(rb, "database_tmp.tcd"))
    time.sleep(2)


# Each scenario: list of steps.  A step is a callable(sim) or ("shot", name, [mask keys]).
def scenarios():
    return {
        "home": [
            ("shot", "home", ["home_clock"]),
        ],
        "albums": [
            lambda s: to_album(s, 0),
            ("shot", "albums_first", []),
            lambda s: s.press("down", wait=COVERS),
            ("shot", "albums_second", []),
            lambda s: s.press("select", wait=2500),
            ("shot", "tracklist", []),
            lambda s: s.press("down", wait=800),
            ("shot", "tracklist_scrolled", []),
            lambda s: s.press("context", wait=1500),
            ("shot", "track_context_menu", []),
            lambda s: s.press("back", wait=1200),
            ("shot", "tracklist_after_menu", []),
            lambda s: s.press("back", wait=COVERS),
            ("shot", "albums_after_back", []),
            lambda s: s.press("back", wait=1500),
            ("shot", "home_after_coverflow", ["home_clock"]),
        ],
        "artists": [
            lambda s: s.press("down", "select", wait=COVERS),
            ("shot", "artists_first", []),
            lambda s: s.press("select", wait=COVERS),
            ("shot", "artist_albums", []),
            lambda s: s.press("back", wait=COVERS),
            ("shot", "artists_after_back", []),
            lambda s: s.press("down", "down", "down", wait=COVERS),
            ("shot", "artists_no_photo", ["pf_text"]),   # long name scrolls
        ],
        "genres": [
            lambda s: s.press("down", "down", "select", wait=COVERS),
            ("shot", "genres_first", []),
            lambda s: s.press("select", wait=COVERS),
            ("shot", "genre_albums", []),
            lambda s: s.press("back", wait=COVERS),
            ("shot", "genres_after_back", []),
        ],
        "playback": [
            lambda s: to_album(s, 1),               # First Light
            lambda s: play_from_tracklist(s, 0),    # 01 Opening
            ("expect_log", "Codec: entering run state"),
            ("shot", "wps", ["wps_time"]),
            lyrics_on,
            ("shot", "lyrics", ["wps_time"]),
            lambda s: s.press("right", wait=3000),  # next: Korean + translation
            ("shot", "lyrics_translation", ["wps_time"]),
            lambda s: s.press("right", wait=3000),  # next: no lyrics
            ("shot", "lyrics_none", ["wps_time"]),
            lyrics_on,                              # off again
            ("shot", "wps_after_lyrics_off", ["wps_time"]),
        ],
        "wps_menu": [
            lambda s: to_album(s, 1),
            lambda s: play_from_tracklist(s, 0),
            lambda s: s.press("wps_context", wait=1500),
            ("shot", "wps_context_menu", []),       # Toggle Lyrics View first
            lambda s: s.press("back", wait=1500),
            ("shot", "wps_after_menu", ["wps_time"]),
        ],
        "lyrics_wrap": [
            lambda s: to_album(s, 2),               # Midnight Sessions
            lambda s: play_from_tracklist(s, 0),    # Blue Hour: long line
            lyrics_on,
            ("shot", "lyrics_wrapped", ["wps_time"]),
        ],
        "lyrics_cjk": [
            lambda s: to_album(s, 0),               # 노래 모음
            lambda s: play_from_tracklist(s, 0),    # 하늘: Japanese + translation
            ("shot", "wps_cjk", ["wps_time"]),
            lyrics_on,
            ("shot", "lyrics_cjk", ["wps_time"]),
        ],
        "long_titles": [
            lambda s: to_album(s, 3),               # the long-titled album
            ("shot", "albums_long_title", ["pf_text"]),
            lambda s: play_from_tracklist(s, 0),
            ("shot", "wps_long_titles", ["wps_time"]),
        ],
        # last: it rebuilds the database (same content) and the cover caches
        "first_boot": [
            fresh_player,
            ("expect", "database built and committed on first boot, no restart",
             lambda s: getattr(s, "first_build_ok", False)),
            lambda s: to_album(s, 0),
            ("shot", "albums_first", []),           # same reference as "albums"
        ],
    }


SKIN_ERRORS = ("skin parse failed", "skin load failed", "image failed to load",
               "unable to load font", "skin: can't open")


def compare(actual, golden, masks):
    a = Image.open(actual).convert("RGB")
    g = Image.open(golden).convert("RGB")
    if a.size != g.size:
        return 1.0, None
    diff = ImageChops.difference(a, g)
    m = Image.new("L", a.size, 255)
    d = ImageDraw.Draw(m)
    for box in masks:
        d.rectangle(box, fill=0)
    px, mp = diff.load(), m.load()
    bad = total = 0
    vis = Image.new("RGB", a.size)
    vp = vis.load()
    for y in range(a.size[1]):
        for x in range(a.size[0]):
            if not mp[x, y]:
                vp[x, y] = (40, 40, 80)
                continue
            total += 1
            if max(px[x, y]) > PIXEL_TOL:
                bad += 1
                vp[x, y] = (255, 0, 0)
    return bad / max(total, 1), vis


def run(device, names, update, keep, setup):
    sim = Sim(device)
    if setup or not os.path.isdir(sim.root):
        print(f"[{device}] building test disk (fixtures + database)...", flush=True)
        sim.setup()
    gdir = os.path.join(GOLDEN, device)
    os.makedirs(gdir, exist_ok=True)
    results = []
    for name, steps in scenarios().items():
        if names and name not in names:
            continue
        sim.reset_state()
        try:
            sim.start()
        except Exception as e:
            results.append((f"{name}", False, f"start failed: {e}"))
            continue
        ok_all = True
        for step in steps:
            if callable(step):
                step(sim)
                continue
            kind = step[0]
            if kind == "expect":
                ok = bool(step[2](sim))
                results.append((f"{name}: {step[1]}", ok, ""))
                ok_all &= ok
                continue
            if kind == "expect_log":
                ok = step[1] in sim.log_text()
                results.append((f"{name}: log has '{step[1]}'", ok, ""))
                ok_all &= ok
                continue
            _, shot, mask_keys = step
            masks = [MASKS[device]["battery"]]
            for k in mask_keys:
                masks += MASKS[device][k]
            out = os.path.join(sim.dir, "shots", f"{shot}.png")
            os.makedirs(os.path.dirname(out), exist_ok=True)
            sim.shot(out)
            gold = os.path.join(gdir, f"{shot}.png")
            if update or not os.path.exists(gold):
                shutil.copy(out, gold)
                results.append((f"{name}: {shot}", True, "reference written"))
                continue
            frac, vis = compare(out, gold, masks)
            ok = frac <= SHOT_TOL
            ok_all &= ok
            detail = f"{frac * 100:.2f}% pixels differ"
            if not ok:
                os.makedirs(FAILDIR, exist_ok=True)
                base = os.path.join(FAILDIR, f"{device}_{shot}")
                shutil.copy(out, base + "_actual.png")
                shutil.copy(gold, base + "_expected.png")
                if vis:
                    vis.save(base + "_diff.png")
            results.append((f"{name}: {shot}", ok, detail))
        errs = [l for l in sim.log_text().splitlines() if l.startswith(SKIN_ERRORS)]
        results.append((f"{name}: no skin errors", not errs, "; ".join(errs[:3])))
        if not keep:
            sim.stop()
    sim.stop()
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", choices=["ipod", "y2"])
    ap.add_argument("--only", help="comma-separated scenario names")
    ap.add_argument("--update", action="store_true", help="write new references")
    ap.add_argument("--keep", action="store_true", help="leave the simulator running")
    ap.add_argument("--no-setup", dest="setup", action="store_false",
                    help="reuse the test disk from the last run")
    a = ap.parse_args()
    names = set(a.only.split(",")) if a.only else None
    failed = 0
    for dev in ([a.device] if a.device else ["ipod", "y2"]):
        t0 = time.time()
        for test, ok, detail in run(dev, names, a.update, a.keep, a.setup):
            print(f"{'PASS' if ok else 'FAIL'} [{dev}] {test}" + (f"  ({detail})" if detail else ""))
            failed += not ok
        print(f"[{dev}] {time.time() - t0:.0f}s")
    print("UI tests:", "all passed" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
