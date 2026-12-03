#!/usr/bin/env python3
"""Check that the iPod and Y2 Rockbox trees carry the same features.

- files that must be identical in both trees
- feature markers that must exist in both trees (functions, tags, strings)
- the Y2 theme in themes/y2 is what tools/theme/build_y2_theme.sh makes from
  the current iPod theme (so a theme edit can't be forgotten on one device)
- intentional differences are listed in INTENTIONAL and printed for review
"""
import os
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def env():
    out = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; env"],
                         capture_output=True, text=True, check=True).stdout
    return dict(l.split("=", 1) for l in out.splitlines() if "=" in l)


E = env()
TREES = {"ipod": E["IPOD_TREE"], "y2": E["Y2_TREE"]}

IDENTICAL = [
    "apps/gui/skin_engine/skin_lyrics.c",
    "apps/gui/skin_engine/skin_lyrics.h",
]

# (file, text) that must appear in both trees
MARKERS = [
    # lyrics, translations, text fitting
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_LYRIC_LINE,           "yl", "|ii"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_LYRIC_WRAPPED,        "yw", "I|II"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_LYRIC_NEEDS_WRAP,     "yt", "IS|I"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_LYRIC_SINGLE,         "ye", "I|I"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_LYRICS_TRANSLATED,    "yx"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_TEXT_ELLIPSIZE,       "yd", "T"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_TEXT_FITS,            "yf", "TS"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_TEXT_ROW,             "yr", "TI"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_LYRICS_AVAILABLE,     "ya"'),
    ("lib/skin_parser/tag_table.c", 'TAG(SKIN_TOKEN_LYRICS_VIEW,          "yv"'),
    ("apps/gui/skin_engine/skin_tokens.c", "case SKIN_TOKEN_LYRIC_NEEDS_WRAP:"),
    ("apps/gui/skin_engine/skin_tokens.c", "case SKIN_TOKEN_TEXT_ROW:"),
    ("apps/SOURCES", "gui/skin_engine/skin_lyrics.c"),
    ("apps/lang/english.lang", "LANG_TOGGLE_LYRICS_VIEW"),
    ("apps/onplay.c", "skin_lyrics_toggle_view"),
    # home screen cover flows
    ("apps/root_menu.h", "GO_TO_PF_GENRES"),
    ("apps/root_menu.c", '"pf:artists"'),
    ("apps/root_menu.c", "ret == GO_TO_PREVIOUS ? GO_TO_ROOT : ret"),
    # PictureFlow browse modes, genre table, themed track list
    ("apps/plugins/pictureflow/pictureflow.c", "static int apply_browse_mode(void)"),
    ("apps/plugins/pictureflow/pictureflow.c", "static int get_genre_table("),
    ("apps/plugins/pictureflow/pictureflow.c", "don't trust a damaged file"),
    ("apps/plugins/pictureflow/pictureflow.c", "static int run_track_list(void)"),
    ("apps/plugins/pictureflow/pictureflow.c", "case ACTION_STD_MENU:   /* iPod: Menu goes back"),
    ("apps/plugins/pictureflow/pictureflow.c", "track_list_ui_update"),
    ("apps/plugins/pictureflow/pictureflow.c", "albums, artists and genres without a picture never get"),
    ("apps/plugins/pictureflow/pictureflow.c", "PF_IMAGE_DIR"),
    ("apps/plugins/pictureflow/pictureflow.c", "case PF_QUIT:"),
    # skin diagnostics (--debugwps), used by the UI tests
    ("apps/gui/skin_engine/skin_parser.c", "skin parse failed: %s line %d col %d"),
    ("apps/gui/skin_engine/skin_parser.c", "skin: image failed to load"),
    ("apps/gui/skin_engine/skin_parser.c", "#ifdef DEBUG_SKIN_ENGINE /* simulator and checkwps only */"),
    ("apps/tagcache.c", "no database: initial build"),
    ("apps/gui/wps.c", "lyrics_keep_awake_update();"),
    ("apps/gui/wps.c", "button = centre_double_press(button);"),
    ("apps/gui/wps.c", "static void album_art_ready_check(void)"),
    ("apps/action.c", "static void volume_everywhere(action_cur_t *cur)"),
    ("apps/gui/wps.c", "if (next != ACTION_NONE && next != ACTION_UNKNOWN)"),
    ("apps/menu.c", "lists->wraparound = false;  /* home menu: stop at the top and bottom */"),
    ("apps/root_menu.c", "static void root_menu_arrange(void)"),
    ("uisimulator/common/backlight-sim.c", 'printf("sim backlight: off\\n");'),
    ("firmware/target/hosted/sdl/button-sdl.c", '"double <key>": two quick taps'),
    ("apps/plugins/pictureflow/pictureflow.c", "bool restart_cache_pass = aa_cache.inspected < pf_idx.album_ct;"),
    ("apps/plugins/pictureflow/pictureflow.c", "cfg->auto_wps = 2;"),
    ("apps/plugins/pictureflow/pictureflow.c", "if((pf_cfg.update_albumart || pf_alt_view() || !verbose)"),
    ("apps/root_menu.h", "#define PICTUREFLOW_ROCK ROCKBOX_DIR \"/rocks/demos/pictureflow.rock\""),
    ("apps/onplay.c", '"pf:open:%s"'),
    ("apps/onplay.c", "plugin_load(PICTUREFLOW_ROCK, param)"),
    ("apps/lang/english.lang", "id: LANG_VIEW_ALBUM"),
    ("apps/plugins/pictureflow/pictureflow.c", '"pf:open:", 8'),
    ("apps/plugins/pictureflow/pictureflow.c", "pf_state = pf_cover_in;  /* flip it over to its tracks */"),
    ("apps/plugins/pictureflow/pictureflow.c", "newest first; \"year order\" only applies to artist + year"),
    ("uisimulator/common/powermgmt-sim.c", "(BATT_MAXMVOLT - BATT_MINMVOLT)) * 100;"),
    ("apps/tagcache.c", "&& !(audio_status() & AUDIO_STATUS_PLAY))"),
    # simulator test hooks
    ("firmware/target/hosted/sdl/button-sdl.c", "RB_SIM_CMDS"),
    ("firmware/target/hosted/sdl/button-sdl.c", '"centrehold "'),
    ("firmware/target/hosted/sdl/button-sdl.c", '"dbinit"'),
    ("firmware/target/hosted/sdl/button-sdl.c", '"chord "'),
    ("firmware/target/hosted/sdl/system-sdl.c", "sim_start_cmd_thread();"),
]

# Known, deliberate differences (printed so they stay visible)
INTENTIONAL = [
    "Lyrics toggle: iPod = Select+Play hotkey + Now Playing menu item (context_wps "
    "setting); Y2 = first item of the long-Centre Now Playing menu (no free button).",
    "PictureFlow art: Y2 prefers <album>.240x240.jpg (480x360 screen); iPod uses the "
    "160px <album>.jpg. iPod also falls back to an image file when embedded art can't "
    "be decoded (the Y2's PictureFlow doesn't read embedded art at all).",
    "View Album: iPod = a context_wps hotkey action (config/ipod.cfg puts it in the "
    "Now Playing menu); Y2 = fixed Now Playing menu item after Toggle Lyrics View.",
    "PictureFlow track list on the Y2: holding Centre opens the track menu (extra "
    "key mapping); the iPod's standard list mapping (hold Select) already does.",
    "Y2 only: Rockbox's own FM radio (MT6627 through /dev/fm, radio-android.c; "
    "themes/ipod/*.fms is its source, scaled for the Y2): the iPod has no tuner.",
        "Y2 only: FM radio opens MediaTek's FM app from native code (V2.5's launcher "
    "picked the stock FM screen, which other apps can't start).",
    "Y2 only: guitar tuner (apps/plugins/tuner.c, home menu after FM Radio) on "
    "the Y2's microphone (app_mic.h; the org.rockbox.y2mic helper app holds the "
    "permission): the iPod has no microphone.",
    "Y2 only: a playback wake lock (pcm-android.c) and playback lines in the "
    "Y2's log: Android can suspend Rockbox mid track change with the screen off.",
    "Y2 only: the power button's double press plays/pauses and triple press "
    "skips (powerkey-android.c reads /dev/input; the iPod has its own buttons).",
    "Y2 only: volume buttons move a whole Android stream step per press "
    "(volume-steps.h; Rockbox's 1 dB step was inaudible there).",
    "Y2 only: 64 MB memory and plugin API 278 (V2.5 used 8 MB; iPod builds have 64; 275: FM input; 276: microphone; 277: keep screen on; 278: 64 MB), "
    "settings_list hotkey table entry, configure/lcd-common simulator fixes "
    "for macOS, first-album-name fix in its (older) PictureFlow.",
    "Missing artist/genre picture: iPod shows Rockbox's '?' slide; the Y2 project "
    "ships its own placeholder (a red 'S').",
]


def read(tree, f):
    with open(os.path.join(tree, f), encoding="utf-8", errors="replace") as fh:
        return fh.read()


def main():
    failed = 0

    def report(ok, msg):
        nonlocal failed
        print(("PASS " if ok else "FAIL ") + msg)
        failed += not ok

    for f in IDENTICAL:
        same = read(TREES["ipod"], f) == read(TREES["y2"], f)
        report(same, f"identical in both trees: {f}")
    for f, text in MARKERS:
        for name, tree in TREES.items():
            report(text in read(tree, f), f"[{name}] {f}: {text[:60]}")
    # the untagged marker reset in the artist/genre slide lists (both trees)
    for name, tree in TREES.items():
        src = read(tree, "apps/plugins/pictureflow/pictureflow.c")
        report("none of these slides is the \"untagged album\" entry" in src,
               f"[{name}] browse views clear the untagged-album marker")

    # Y2 theme is up to date with the iPod theme
    with tempfile.TemporaryDirectory() as tmp:
        # the same script (and so the same Y2 substitutions) that made themes/y2
        r = subprocess.run([os.path.join(REPO, "tools", "theme", "build_y2_theme.sh"), tmp],
                           capture_output=True, text=True)
        if r.returncode:
            report(False, f"rebuild Y2 theme: {r.stderr.strip()[-300:]}")
        else:
            d = subprocess.run(["diff", "-rq", "-x", "*.fnt", "-x", "*.txt",
                                os.path.join(tmp, ".rockbox"),
                                os.path.join(REPO, "themes", "y2", ".rockbox")],
                               capture_output=True, text=True)
            report(d.returncode == 0 or not d.stdout.strip() or
                   all("Only in" in l and ".fnt" in l for l in d.stdout.splitlines()),
                   "themes/y2 matches a fresh build from the iPod theme"
                   + ("" if d.returncode == 0 else f"\n{d.stdout.strip()[:600]}"))

    print("\nIntentional differences:")
    for line in INTENTIONAL:
        print("  - " + line)
    print("\nparity:", "all passed" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
