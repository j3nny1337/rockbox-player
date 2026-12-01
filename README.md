# Rockbox player customisations — v1.1

Synced, translated lyrics and cover-flow browsing for Rockbox on two players,
with the Adwaitapod theme:

| | iPod Video (5th gen) | Innioasis Y2 |
|---|---|---|
| Screen | 320×240 | 480×360 |
| Rockbox | upstream (`$IPOD_TREE`, branch `ipod-custom`) | Rockbox Y2 V2.5 (`$Y2_TREE`, branch `lyrics-coverflow-v2.5`) |
| Theme | `themes/ipod` (edited Adwaitapod) | `themes/y2` (built 1.5× from the iPod theme) |
| Album art | `<album>.jpg`, 160 px | `<album>.240x240.jpg`, 240 px |
| Lyrics toggle | Select+Play, or the Now Playing menu | Now Playing menu (hold Centre), first item |

## Features

- **Lyrics page** on Now Playing: synced `.lrc` lyrics with the previous, current
  and next line; long lines wrap onto two rows; translations (`[tr:en]` files)
  shown under the original line. New theme tags `%yl %yw %yt %ye %yx %ya %yv`.
- **Song info that fits**: `%yd` (cut with "..."), `%yf` (does it fit?) and
  `%yr` (two-row wrap) let the theme size text instead of scrolling it.
- **Home screen cover flows**: Albums, Artists (photos) and Genre (tiles).
  Choosing an artist or genre shows its albums; Back returns to it.
- **Album track lists** in the cover flow use Rockbox's standard, themed list.
- **Genre table cache** so Genre doesn't search the database each time.

## Layout

```
config/        settings for each player (theme, album art, lyrics hotkey)
themes/ipod    the edited Adwaitapod .wps/.sbs (bitmaps/fonts come from the original download)
themes/y2      the 480x360 build (fonts are built locally: tools/theme/build_y2_fonts.sh)
tools/         theme and font scaling, simulator control, library scripts,
               y2fw/ (Y2 device build and rom_y2.zip), y2/ (Y2 install: guide, card copy)
tests/         unit, parity, theme, library and UI tests (see docs/TESTING.md)
docs/          INSTALL.md (putting it on the players), TESTING.md, Y2_FIRMWARE.md
```

Paths to the Rockbox trees, the theme download and the music library are in
`tools/env.sh` (each can be overridden from the environment).

## Quick start

```sh
tools/setup.sh                 # Python environment for the tools and tests
tools/build_sims.sh            # build both simulators
tools/theme/build_y2_fonts.sh  # Y2 fonts (about a minute; not in git)
tests/run_all.sh               # everything; --quick skips the UI tests
tools/y2fw/build_rom.sh        # Y2 firmware package (docs/Y2_FIRMWARE.md)
tools/y2/y2.py guide           # install on the Y2, step by step (docs/INSTALL.md)
```

Licences: Rockbox is GPL-2.0-or-later; Adwaitapod is CC-BY-SA (Dook); Cantarell
and Noto Sans CJK are OFL.
