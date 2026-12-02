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
import re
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
# if more than SHOT_TOL of the unmasked pixels differ. A shot is retried until
# it matches its reference or SHOT_DEADLINE seconds pass: screens that load
# lazily (cover flow neighbours) pass as soon as they're ready instead of
# after a fixed wait. --update keeps the full fixed waits (COVERS_SETTLED), so
# references are taken from settled screens.
PIXEL_TOL = 40
SHOT_TOL = 0.004

# Regions (x0, y0, x1, y1) that legitimately change between runs.
MASKS = {
    "ipod": {
        "battery": (258, 0, 320, 24),   # the percentage (x 262-317)
        "home_clock": [(80, 0, 240, 24), (184, 26, 320, 116)],
        "wps_time": [(0, 196, 320, 240)],
        "pf_text": [(0, 176, 320, 240)],          # long names scroll
        "fm_freq": [(8, 18, 172, 182), (70, 205, 320, 235)],   # how far a held key tuned
    },
    "y2": {
        "battery": (387, 0, 480, 36),
        "home_clock": [(120, 0, 360, 36), (276, 40, 480, 176)],
        "wps_time": [(0, 294, 480, 360)],
        "pf_text": [(0, 264, 480, 360)],
        "fm_freq": [(12, 27, 258, 273), (105, 307, 480, 353)],
        # the recorder: the live level, the time, the file's name (the clock)
        "rec_meter": [(262, 200, 480, 270)],
        "rec_time": [(15, 30, 255, 200)],
        "rec_file": [(0, 300, 480, 360)],
    },
}


def lyrics_on(sim):
    """Toggle the lyrics page: iPod hotkey (Select+Play); Y2 context menu, 1st item."""
    if sim.device == "ipod":
        sim.press("lyrics", wait=1200)
    else:
        sim.press("wps_context", "w800", "select", wait=1200)


# The Y2's PictureFlow loads neighbouring covers lazily. When comparing, the
# shot retries cover the rest (run() sets COVERS); --update waits it out.
COVERS_SETTLED = 5000
COVERS = 1000
SHOT_DEADLINE = 12.0
SHOT_RETRY = 0.5


def to_album(sim, n_down):
    """Home > Albums cover flow, then n_down covers along."""
    sim.press("select", "w5000", *(["down"] * n_down), wait=COVERS)


def play_from_tracklist(sim, n_down=0):
    """On a cover: flip it, pick a track: it plays and Now Playing opens by
    itself (PictureFlow's WPS integration "via track list")."""
    sim.press("select", "w2500", *(["down"] * n_down), "select", wait=3000)


def fm_presets_text(sim):
    p = os.path.join(sim.root, ".rockbox", "fmpresets", "favourites.fmr")
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def pf_cfg_text(sim):
    for rel in ("rocks/demos/pictureflow.cfg", "rocks.data/pictureflow.cfg"):
        p = os.path.join(sim.root, ".rockbox", rel)
        if os.path.exists(p):
            return open(p, encoding="utf-8", errors="replace").read()
    return ""


def uncached_covers(sim):
    """Remove the cached covers, so PictureFlow's background cover pass is
    still running when the sort changes (it used to refuse: "Wait for cache")."""
    for d, _, fs in os.walk(os.path.join(sim.root, ".rockbox")):
        for f in fs:
            if f.endswith(".pfraw"):
                os.remove(os.path.join(d, f))


def short_backlight(sim):
    """iPod: 3 s backlight timeout, to see whether the lyrics view holds it."""
    if sim.device != "ipod":
        return
    sim.stop()
    with open(os.path.join(sim.root, ".rockbox", "config.cfg"), "a") as cfg:
        cfg.write("\nbacklight timeout: 3\n")
    sim.start()


# the home screen's volume slider (Y2)
VOLUME_SLIDER = (282, 186, 476, 236)


def volume_slider_moved(sim):
    """The home volume slider after the presses vs the untouched home reference
    (the slider only: the list next to it can differ for other reasons)."""
    shot = os.path.join(sim.dir, "shots", "home_after_volume_in_coverflow.png")
    a = Image.open(shot).convert("RGB").crop(VOLUME_SLIDER)
    b = Image.open(os.path.join(GOLDEN, sim.device, "home.png")).convert("RGB").crop(VOLUME_SLIDER)
    r, g, bl = ImageChops.difference(a, b).split()
    over = ImageChops.lighter(ImageChops.lighter(r, g), bl).point(lambda v: 255 if v > PIXEL_TOL else 0)
    return over.histogram()[255] > 100


def big_track_transition(sim):
    """Play a track bigger than the Y2's old 7.25 MB memory into a short
    interlude and a closer, on a separate disk (the shared test library
    stays as it is). With 8 MB, Rockbox kept retrying to load the next track
    while the big one buffered and could stall at the interlude: title shown,
    no art, no sound (Tinashe's Popstar, tracks 11-13)."""
    from simctl import ensure_transition_fixtures
    sim.stop()
    t = Sim(sim.device, work=sim.device + "-transition")
    try:
        t.setup(fixtures=ensure_transition_fixtures())   # fresh: no plugins from an older build
        t.reset_state()
        t.start()
        mark = len(t.log_text())
        to_album(t, 0)
        play_from_tracklist(t, 0)
        deadline = time.time() + 150        # 51 s of audio; the simulator plays slower
        while time.time() < deadline:       # all three tracks started
            if t.log_text()[mark:].count("Codec: entering run state") >= 3:
                break
            time.sleep(3)
        log = t.log_text()[mark:]
        sim.transition_codecs = log.count("Codec: entering run state")
        sim.transition_retries = sum(1 for l in log.splitlines()
                                     if l.startswith("Read metadata for") and "02 Interlude" in l)
        sim.transition_failed_handles = log.count("failed to add handle")
    finally:
        t.stop()
    sim.start()


def mic_tone(sim, hz, cents=0.0, secs=4, rate=16000):
    """What the simulated microphone hears (/sim_mic.raw, looped): a guitar-
    like tone, hz detuned by cents; None: silence. Replaced in one step, so
    the simulator never reads half a file."""
    path = os.path.join(sim.root, "sim_mic.raw")
    if hz is None:
        if os.path.exists(path):
            os.remove(path)
        return
    import math, struct
    f = hz * 2 ** (cents / 1200)
    harm = (1, .6, .4, .25, .15)
    data = b"".join(struct.pack("<h", int(2000 * sum(
        a * math.sin(2 * math.pi * f * (k + 1) * t / rate) for k, a in enumerate(harm))))
        for t in range(int(rate * secs)))
    open(path + ".tmp", "wb").write(data)
    os.replace(path + ".tmp", path)


def tuner_cfg_text(sim):
    for rel in ("rocks.data/tuner.cfg", "rocks/apps/tuner.cfg"):
        p = os.path.join(sim.root, ".rockbox", rel)
        if os.path.exists(p):
            return open(p, encoding="utf-8", errors="replace").read()
    return ""


def recordings(sim):
    d = os.path.join(sim.root, "Recordings")
    return sorted(os.path.join(d, f) for f in os.listdir(d)) if os.path.isdir(d) else []


def wav_ok(path, min_secs, max_secs):
    """A WAV Rockbox (and anything else) reads: 44.1 kHz mono 16-bit, the
    header's sizes matching the file, min..max seconds long."""
    import wave
    try:
        with wave.open(path) as w:
            secs = w.getnframes() / w.getframerate()
            ok = (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (44100, 1, 2)
    except Exception as e:
        print(f"    {path}: {e}")
        return False
    print(f"    {os.path.basename(path)}: {secs:.1f} s")
    return ok and min_secs <= secs <= max_secs


def recorder_cfg_text(sim):
    for rel in ("rocks.data/recorder.cfg", "rocks/apps/recorder.cfg"):
        p = os.path.join(sim.root, ".rockbox", rel)
        if os.path.exists(p):
            return open(p, encoding="utf-8", errors="replace").read()
    return ""


def log_mark(sim):
    sim.log_mark = len(sim.log_text())


def backlight_went_off(sim):
    return "sim backlight: off" in sim.log_text()[getattr(sim, "log_mark", 0):]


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
            ("shot", "wps_after_menu", ["wps_time", "home_clock"]),   # iPod: home
            lambda s: s.press("back", wait=COVERS),
            ("shot", "after_wps_back", ["home_clock", "wps_time"]),   # Y2: home, iPod: Now Playing
        ],
        # the home menu stops at the top: up from Albums stays on Albums
        "home_no_wrap": [
            lambda s: s.press("up", wait=1000),
            ("shot", "home_up_at_top", ["home_clock"]),
        ],
        # while something plays, Now Playing is the first home menu item
        "now_playing_first": [
            lambda s: to_album(s, 1),
            lambda s: play_from_tracklist(s, 0),
            lambda s: s.press("back", wait=3000),       # Now Playing -> cover flow
            lambda s: s.press("back", wait=1500),       # -> home
            ("shot", "home_while_playing", ["home_clock"]),
        ],
        # Now Playing: double Centre toggles the lyrics view; a single press
        # keeps its job (Y2 play/pause, iPod browse)
        "centre_double": [
            lambda s: to_album(s, 1),
            lambda s: play_from_tracklist(s, 0),
            lambda s: s.press("centre_double", wait=1500),
            ("shot", "lyrics_by_double_press", ["wps_time"]),
            lambda s: s.press("centre_double", wait=1500),
            ("shot", "wps_after_double_press", ["wps_time"]),
            lambda s: s.press("select", wait=1500),
            ("shot", "after_single_centre", ["wps_time", "home_clock"]),
        ],
        # Y2: the volume buttons work in the cover flow too ("Keypad +": the
        # simulator turns Page Up into a screen touch on touchscreen targets;
        # they used to
        # work only on Now Playing and in lists); the home slider shows it
        "volume_everywhere": [
            lambda s: to_album(s, 0),
            lambda s: s.device == "y2" and s.press(*(["Keypad +"] * 10), wait=1000),
            lambda s: s.press("back", wait=1500),
            ("shot", "home_after_volume_in_coverflow", ["home_clock"]),
            ("expect", "the volume changed (home slider differs from the untouched home)",
             lambda s: s.device != "y2" or volume_slider_moved(s)),
        ],
        # a track bigger than the old Y2 memory plays into a short interlude
        # and on to the next track (the Popstar stall)
        "big_track_transition": [
            big_track_transition,
            ("expect", "the long track, the interlude and the closer all start (no stall)",
             lambda s: getattr(s, "transition_codecs", 0) >= 3),
            ("expect", "the next track isn't re-read over and over (buffer big enough)",
             lambda s: getattr(s, "transition_retries", 99) <= 2),
        ],
        # Now Playing > View Album: the playing song's album, track list open
        # with the song selected; Back: its cover; Back: Now Playing again
        "view_album": [
            lambda s: to_album(s, 1),               # First Light
            lambda s: play_from_tracklist(s, 1),    # 02 Second Song
            lambda s: s.press("wps_context", wait=1500),
            # Y2: right under Toggle Lyrics View; iPod: the context_wps items
            # come after the 5 standard ones (Toggle Lyrics View, View Album)
            lambda s: s.press(*(["down"] * (6 if s.device == "ipod" else 1)), wait=800),
            ("shot", "view_album_menu", []),
            lambda s: s.press("select", wait=6000),
            ("shot", "view_album", []),
            lambda s: s.press("back", wait=4000),
            ("shot", "view_album_cover", ["pf_text"]),
            lambda s: s.press("back", wait=3000),
            ("shot", "view_album_back_to_wps", ["wps_time"]),
        ],
        # Y2 FM radio (Rockbox's own), with the Y2's real buttons ("dpad":
        # the simulator's arrow keys are touch-grid buttons): the wheel
        # seeks (the simulator's tuner has two stations, 89.1 and 99.5),
        # Centre makes a favourite, Prev/Next (left/right) go through the
        # favourites and held tune in steps, Play/Pause mutes the radio
        # instead of starting the music, held Centre: menu
        "fm_radio": [
            lambda s: s.press(*(["down"] * 8), wait=1000),
            ("shot", "home_fm_radio", ["home_clock"]),
            lambda s: s.press("select", wait=3000),
            ("shot", "fm_radio", []),                       # 87.9, no signal
            lambda s: s.press("dpad down", wait=6000),
            ("shot", "fm_seek", []),                        # seeks to 89.1
            lambda s: s.press("select", wait=2500),
            ("shot", "fm_favourite", []),                   # Favourite, 1 of 1
            ("expect", "favourite saved in fmpresets/favourites.fmr",
             lambda s: "89100000:" in fm_presets_text(s)),
            lambda s: s.press("dpad down", wait=8000),
            lambda s: s.press("select", wait=2500),         # 99.5: favourite 2
            lambda s: s.press("dpad left", wait=2000),
            ("shot", "fm_prev_favourite", []),              # back to 89.1, 1 of 2
            lambda s: s.press("dpad right", wait=2000),
            ("shot", "fm_next_favourite", []),              # 99.5, 2 of 2
            lambda s: s.press("dpad left 1200", wait=2500),
            ("shot", "fm_fine_tuned", ["fm_freq"]),         # off the favourite: "FM Radio"
            # five quick wheel clicks: one seek at a time, absorbed while
            # it runs, so it ends on a station and doesn't keep going
            lambda s: s.press(*(["dpad down"] * 5), wait=9000),
            ("shot", "fm_after_fast_wheel", []),            # on a station, settled
            lambda s: s.press("play", wait=2000),
            ("expect", "Play/Pause doesn't start the music behind the radio",
             lambda s: "Codec: entering run state" not in s.log_text()),
            lambda s: s.press("centrehold 1200", wait=2000),
            ("shot", "fm_menu", []),
            # favourites come back after a restart (killing the simulator
            # skips Rockbox's shutdown save, so the station is the one at the
            # last settings write: 99.5, when it became a favourite)
            lambda s: s.press("back", "w2000"),
            lambda s: (s.stop(), s.start(), s.press("w3000")),
            lambda s: s.press(*(["down"] * 8), "select", wait=3000),
            ("shot", "fm_after_restart", []),
        ],
        # Y2 guitar tuner (home menu, after FM Radio), listening to the
        # simulated microphone: a string's note, how far off, the string;
        # the wheel changes the tuning (Standard ... Chromatic)
        "tuner": [
            lambda s: mic_tone(s, 110.0, +12),              # A string, 12 cents sharp
            lambda s: s.press(*(["down"] * 9), wait=1000),
            ("shot", "home_tuner", ["home_clock"]),
            lambda s: s.press("select", wait=5000),
            ("shot", "tuner_a_sharp", []),
            lambda s: (mic_tone(s, 82.41, -2), time.sleep(6)),   # low E, in tune
            ("shot", "tuner_e_in_tune", []),
            lambda s: s.press("dpad down", wait=6000),      # Drop D: E is 2 semitones sharp
            ("shot", "tuner_drop_d", []),
            lambda s: (mic_tone(s, None), time.sleep(5)),   # quiet: held, then cleared
            ("shot", "tuner_quiet", []),
            lambda s: s.press(*(["dpad down"] * 6), wait=1000),   # to Chromatic
            lambda s: (mic_tone(s, 466.16), time.sleep(6)), # A#4
            ("shot", "tuner_chromatic", []),
            lambda s: (mic_tone(s, None), s.press("back", wait=2500)),
            ("expect", "the tuning is remembered (tuner.cfg: Chromatic)",
             lambda s: re.search(r"^tuning:\s*7$", tuner_cfg_text(s), re.M)),
            ("shot", "tuner_back_home", ["home_clock"]),
        ],
        # Y2 recorder (home menu, after Tuner): the level meter before
        # recording, Centre records/pauses, the wheel sets the gain, Menu
        # saves a WAV in Recordings; a headset mic shows as the input
        "recorder": [
            lambda s: mic_tone(s, 220.0),                   # something to hear
            lambda s: s.press(*(["down"] * 10), wait=1000),
            ("shot", "home_recorder", ["home_clock"]),
            lambda s: s.press("select", wait=4000),
            ("shot", "recorder_ready", ["rec_meter"]),
            lambda s: s.press("dpad down", "dpad down", wait=1500),   # +12 dB
            lambda s: s.press("select", wait=6000),         # record ~6 s
            ("shot", "recorder_recording", ["rec_meter", "rec_time", "rec_file"]),
            lambda s: s.press("select", wait=3000),         # pause
            ("shot", "recorder_paused", ["rec_meter", "rec_time", "rec_file"]),
            lambda s: (open(os.path.join(s.root, "sim_mic_headset"), "w").close(),
                       s.press("select", wait=4000)),       # resume, headset in
            ("shot", "recorder_headset", ["rec_meter", "rec_time", "rec_file"]),
            lambda s: s.press("back", wait=4000),           # stop: saved
            ("expect", "one recording saved in Recordings",
             lambda s: len(recordings(s)) == 1),
            ("expect", "it's a 44.1 kHz mono WAV of the recorded time (~10 s, not the pause)",
             lambda s: recordings(s) and wav_ok(recordings(s)[0], 7, 13)),
            ("shot", "recorder_saved", ["rec_meter", "rec_file"]),
            lambda s: (mic_tone(s, None), os.remove(os.path.join(s.root, "sim_mic_headset")),
                       s.press("back", wait=2500)),         # leave
            ("expect", "the gain is remembered (recorder.cfg: +12 dB)",
             lambda s: re.search(r"^gain:\s*12$", recorder_cfg_text(s), re.M)),
            ("shot", "recorder_back_home", ["home_clock"]),
        ],
        # sorting by year puts the newest first
        "year_sort": [
            lambda s: s.press("select", wait=1500),
            lambda s: s.press("pf_menu", wait=1500),
            lambda s: s.press("select", wait=1500),          # Sort albums by
            lambda s: s.press("down", "down", "select", wait=COVERS),   # Year
            lambda s: s.press(*(["up"] * 4), wait=COVERS),    # to the start
            ("shot", "albums_by_year_first", ["pf_text"]),   # D (2020)
            lambda s: s.press(*(["down"] * 4), wait=COVERS),  # to the end
            ("shot", "albums_by_year_last", ["pf_text"]),    # B (1999)
        ],
        # the sort applies at once, even while covers are still being cached
        "sort_order": [
            uncached_covers,
            lambda s: s.press("select", wait=1500),          # Albums, at once
            lambda s: s.press("pf_menu", wait=1500),
            ("shot", "pf_menu", []),
            lambda s: s.press("select", wait=1500),          # Sort albums by
            ("shot", "sort_options", []),                    # top to bottom on both
            lambda s: s.press("down", "down", "down", "select", wait=COVERS),   # Name
            ("shot", "albums_sorted_by_name", []),
            lambda s: s.press("back", wait=1500),            # PictureFlow saves on exit
            ("expect", "sort saved in pictureflow.cfg",
             lambda s: "sort albums by: name" in pf_cfg_text(s)),
            lambda s: s.press("select", wait=COVERS),
            ("shot", "albums_sorted_reopened", []),          # same order as before leaving
        ],
        # iPod: the lyrics view holds the backlight on (Y2: Android wake lock,
        # checked on hardware; its simulator has no backlight)
        "lyrics_awake": [
            short_backlight,
            lambda s: to_album(s, 1),
            lambda s: play_from_tracklist(s, 0),
            lyrics_on,
            log_mark,
            lambda s: time.sleep(8),
            ("expect", "backlight stays on while the lyrics view shows",
             lambda s: s.device != "ipod" or not backlight_went_off(s)),
            lyrics_on,                                        # off
            log_mark,
            lambda s: time.sleep(8),
            ("expect", "backlight times out again without the lyrics view",
             lambda s: s.device != "ipod" or backlight_went_off(s)),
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
    """(fraction of unmasked pixels that differ, diff image or None)."""
    a = Image.open(actual).convert("RGB")
    g = Image.open(golden).convert("RGB")
    if a.size != g.size:
        return 1.0, None
    r, gr, b = ImageChops.difference(a, g).split()
    over = ImageChops.lighter(ImageChops.lighter(r, gr), b).point(
        lambda v: 255 if v > PIXEL_TOL else 0)
    m = Image.new("L", a.size, 255)
    d = ImageDraw.Draw(m)
    for box in masks:
        d.rectangle(box, fill=0)
    bad_mask = ImageChops.multiply(over, m)
    frac = bad_mask.histogram()[255] / max(m.histogram()[255], 1)
    vis = None
    if frac > SHOT_TOL:
        vis = Image.new("RGB", a.size)
        vis.paste((40, 40, 80), mask=ImageChops.invert(m))
        vis.paste((255, 0, 0), mask=bad_mask)
    return frac, vis


# scenarios for one device only
DEVICE_ONLY = {"fm_radio": "y2",       # the iPod has no tuner
               "tuner": "y2",          # nor a microphone
               "recorder": "y2"}


def run(device, names, update, keep, setup):
    global COVERS
    COVERS = COVERS_SETTLED if update else 1000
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
        if DEVICE_ONLY.get(name, device) != device:
            continue
        sim.reset_state()
        try:
            sim.start()
        except Exception as e:
            results.append((f"{name}", False, f"start failed: {e}"))
            continue
        ok_all = True
        try:
            ok_all = run_steps(sim, name, steps, device, gdir, update, results)
        except Exception as e:      # one broken scenario mustn't stop the rest
            results.append((f"{name}", False, f"{type(e).__name__}: {e}"))
            ok_all = False
        errs = [l for l in sim.log_text().splitlines() if l.startswith(SKIN_ERRORS)]
        results.append((f"{name}: no skin errors", not errs, "; ".join(errs[:3])))
        if not keep:
            sim.stop()
    sim.stop()
    return results


def run_steps(sim, name, steps, device, gdir, update, results):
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
        gold = os.path.join(gdir, f"{shot}.png")
        if update or not os.path.exists(gold):
            sim.shot(out)
            shutil.copy(out, gold)
            results.append((f"{name}: {shot}", True, "reference written"))
            continue
        deadline = time.time() + SHOT_DEADLINE
        while True:
            sim.shot(out)
            frac, vis = compare(out, gold, masks)
            if frac <= SHOT_TOL or time.time() >= deadline:
                break
            time.sleep(SHOT_RETRY)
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
    return ok_all


def run_parallel(args):
    """Both devices at once, each in its own process; output kept per device."""
    import subprocess
    from simctl import ensure_fixtures
    ensure_fixtures()               # shared by both: build it once, first
    t0 = time.time()
    procs = {dev: subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "--device", dev] + args,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
             for dev in ("ipod", "y2")}
    failed = 0
    for dev, p in procs.items():
        out, _ = p.communicate()
        print("\n".join(l for l in out.splitlines() if not l.startswith("UI tests:")))
        failed += p.returncode != 0
    print(f"[both] {time.time() - t0:.0f}s")
    print("UI tests:", "all passed" if not failed else "FAILED (see above)")
    return 1 if failed else 0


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
    if not a.device:
        return run_parallel(sys.argv[1:])
    failed = 0
    for dev in [a.device]:
        t0 = time.time()
        for test, ok, detail in run(dev, names, a.update, a.keep, a.setup):
            print(f"{'PASS' if ok else 'FAIL'} [{dev}] {test}" + (f"  ({detail})" if detail else ""))
            failed += not ok
        print(f"[{dev}] {time.time() - t0:.0f}s")
    print("UI tests:", "all passed" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
