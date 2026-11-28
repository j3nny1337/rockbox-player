# Installing on the players

## iPod Video (5th gen)

1. Build Rockbox for `ipodvideo` from `$IPOD_TREE` (needs the ARM toolchain;
   `tools/rockboxdev.sh`), install it with the Rockbox Utility as usual.
2. Copy the original Adwaitapod theme's `.rockbox` folder to the iPod, then
   `themes/ipod/adwaitapod_dark_simplified.wps` over the one in `.rockbox/wps/`.
3. Copy `$RB_DATA/pictureflow/` to `/.rockbox/pictureflow/` (artist photos, genre tiles).
4. Apply the settings in `config/ipod.cfg` (or copy it to `/.rockbox/config.cfg`).
   The important ones:
   - `album art: prefer image file` — uses the small 160 px `<album>.jpg`
   - `context_wps: Toggle Lyrics View, Toggle Lyrics View, ...` — the first
     entry is the Select+Play hotkey, the second puts it in the Now Playing menu
5. Settings → General Settings → Database → Initialize Now, then restart.

## Innioasis Y2

1. Build the Android app from `$Y2_TREE` (Android NDK r10e; see the Y2-Rockbox
   project's tools) and swap it into their published system image. Only flash
   through their guarded updater; keep a stock 3.1.7 package for recovery.
2. Copy `themes/y2/.rockbox` (after `tools/theme/build_y2_fonts.sh`) into the
   Y2's `.rockbox` folder, merging — never replace the whole folder.
3. Copy `$RB_DATA/pictureflow/` to `/.rockbox/pictureflow/`.
4. Apply `config/y2.cfg` (`album art: prefer image file` picks `<album>.240x240.jpg`).
5. Initialize the database (Settings → General Settings → Database).

## Hardware checklist (things the simulators can't show)

- [ ] Y2: hold Centre on Now Playing opens the menu; Toggle Lyrics View is first
- [ ] Y2: hold Centre in an album's track list opens the track menu (no track starts)
- [ ] iPod: Select+Play toggles the lyrics page
- [ ] Album art shows for the 21 albums with accented/non-Latin names
      (`tests/library/check_library.py` lists them) — FAT may store the names differently
- [ ] Cover flow speed with the whole library (first cover cache build)
- [ ] Clock and battery widgets (the simulators have no real clock/battery)
- [ ] Y2 Bluetooth playback while on the lyrics page
