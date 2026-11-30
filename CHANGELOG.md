# Changelog

## Unreleased

- Fix (Y2): the home-screen cover-flow entries said "Can't open .../pictureflow.rock".
  V2.5 unpacks plugins to /sdcard/.rockbox, not the app's data directory the
  core looked in; they now open it from where V2.5 puts it, like V2.5's own
  PictureFlow shortcut. iPod unchanged.
- Tests: `tools/y2fw/check_runtime.py` checks every firmware package against a
  model of where V2.5 puts files on the player (core and plugin paths,
  config.cfg, skin images and fonts, the app's unpack rules). Runs in every
  build; a failing package is discarded. It fails on v1.1 and passes the fix.

## v1.1 — 2026-11-29 — Y2 on Rockbox Y2 V2.5, automated install

- Y2 tree moved onto the V2.5 source (branch `lyrics-coverflow-v2.5`); v1.0
  applied unchanged (V2.5 only changed version strings and the default theme).
- Y2 firmware package: `tools/y2fw/build_rom.sh` builds `rom_y2.zip` = official
  V2.5 with our core and changed resources swapped in (docs/Y2_FIRMWARE.md).
  Native build runs on macOS (NDK r10e under Rosetta), no Linux VM.
- Fix (both trees): the skin load diagnostics broke the device build; they are
  now compiled only into simulator and checkwps builds.
- Automated Y2 install: `tools/y2/y2.py guide` backs up the Y2, formats the
  card, copies the library (FAT-safe names, library untouched), fetches and
  checks Updater CE, builds/verifies and hands over the firmware, then checks
  the result. The firmware ships the theme, fonts, settings and artist/genre
  images, so the first boot needs no setup.
- Both trees: with database auto update on and no database yet, the first
  boot builds the database by itself and commits it without a restart (not
  while music plays).
- Tests: Y2 device build + package in `tests/run_all.sh`; `first_boot` UI
  scenario; Y2 UI tests run with the shipped config; unit tests for the
  sparse-image, resource-zip, card-copy and config tools.

## v1.0 — 2026-11-27

First release for both players (Rockbox trees tagged `v1.0`: `$IPOD_TREE`
branch `ipod-custom`, `$Y2_TREE` branch `lyrics-coverflow`).

- Lyrics page with translations, two-row wrapping and fitted song info (Adwaitapod).
- Albums / Artists / Genre cover flows on the home screen; themed album track lists.
- Y2: 480x360 Adwaitapod (theme and fonts scaled 1.5x, CJK from Noto Sans CJK),
  240px album art, lyrics toggle in the Now Playing menu.
- Fixes found in the v1.0 quality pass: Y2 first album name hidden in the cover
  flow; artist name hidden in the artist view; artist cover cache rescanned on
  every visit; damaged genre cache could be read out of bounds; Menu didn't leave
  the iPod track list; track list blanked when playback started; Y2 simulator
  status bar never updated; the iPod's Now Playing menu lacked Toggle Lyrics View.
- Tests: lyrics unit tests (both trees, sanitizers), tools unit tests, parity
  checks, theme validation, library audit, and headless UI tests on both
  simulators against reviewed references.
