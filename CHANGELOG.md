# Changelog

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
