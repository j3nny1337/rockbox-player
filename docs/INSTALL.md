# Installing on the players

## iPod Video (5th gen)

1. Build Rockbox for `ipodvideo` from `$IPOD_TREE` (needs the ARM toolchain;
   `tools/rockboxdev.sh`), install it with the Rockbox Utility as usual.
2. Copy the original Adwaitapod theme's `.rockbox` folder to the iPod, then
   `themes/ipod/adwaitapod_dark_simplified.wps` and `.sbs` over the ones in
   `.rockbox/wps/`.
3. Copy `$RB_DATA/pictureflow/` to `/.rockbox/pictureflow/` (artist photos, genre tiles).
4. Apply the settings in `config/ipod.cfg` (or copy it to `/.rockbox/config.cfg`).
   The important ones:
   - `album art: prefer image file` — uses the small 160 px `<album>.jpg`
   - `context_wps: Toggle Lyrics View, Toggle Lyrics View, ...` — the first
     entry is the Select+Play hotkey, the second puts it in the Now Playing menu
     and `View Album` (the playing song's album in the cover flow) comes next
5. Settings → General Settings → Database → Initialize Now, then restart.

## Innioasis Y2

One command walks through the whole install and does every part a Mac can do:

```sh
tools/y2/y2.py guide
```

| Step | Automated | Your hands |
|---|---|---|
| 1. Back up | copies the Y2's internal storage to `~/Backups/Y2-internal-<date>` and checks it | turn USB Storage on (stock mode) |
| 2. Card | formats the microSD FAT32 `Y2MUSIC` (asks twice, refuses internal or wrong-size disks), turns Spotlight off, copies the library in the background with FAT-safe names, checks every file | put the card in the reader |
| 3. Updater | downloads Updater CE for Mac, checks the image and its code signature, opens it | drag it to Applications (once) |
| 4. Firmware | builds or verifies `rom_y2.zip`, selects it in Finder, puts its path on the clipboard, opens Updater CE | Install / Restore → paste the path → Start Flash in the Install Tool, plug in when asked, pinhole |
| 5. First boot | the firmware unpacks the theme, fonts, settings, artist photos and genre tiles | insert the card, power on; Settings → General Settings → Database → Initialize Now, wait, restart (database auto update stays off: it crashed Rockbox on the Y2) |
| 6. Check | confirms our build, theme, settings and database are on the Y2 | turn USB Storage on |
| Later | `y2.py settings` copies this repo's Y2 settings onto the player (a reflash keeps the old ones); your volume etc. stay | turn USB Storage on |

Every step also runs on its own (`y2.py status | updater | firmware | backup |
format-card | music | images | check`). Later library changes: `y2.py music`
(only new or changed files; `--delete` mirrors removals). New artist photos:
`y2.py images`.

The card keeps the library's folder layout under `/Music`. Names FAT32 can't
hold (`:` `?` `"` and trailing dots) are changed on the card only; a track and
its `.lrc` always get the same name. The library itself is never modified.

The flash itself is left to the Innioasis Install Tool: it's the qualified way
to write the Y2, and it erases internal storage (not the microSD) like any
V2.5 install. To go back, install the official V2.5 `rom_y2.zip` the same way.
How the firmware is built: docs/Y2_FIRMWARE.md.

## Hardware checklist (things the simulators can't show)

- [ ] Y2: our `rom_y2.zip` installs (Install Tool accepts a package not in its catalogue)
      and boots to Rockbox in about 28 s; System → Rockbox Info shows our build
- [ ] Y2: Boot Settings (Volume Down at power-on) still switches Rockbox ↔ Stock
- [ ] Y2: first boot starts with the Adwaitapod theme; Initialize Now + restart
      builds the database with the card in (`y2.py check` confirms both)
- [ ] Y2: restarting with a full database comes back to Rockbox (no black screen)
- [ ] Y2: double Centre on Now Playing toggles the lyrics view; a single press still pauses
- [ ] Y2: with the lyrics view on and music playing, the screen stays on past the screen timeout
- [ ] Y2: Sort albums by (hold Centre in the cover flow) re-orders at once on the full library
- [ ] Y2: picking a track in an album's track list opens Now Playing
- [ ] Y2: a track picked from the cover flow shows its album art on Now Playing
      straight away (Now Playing now redraws when art finishes loading)
- [ ] Y2: hold Centre on Now Playing opens the menu; Toggle Lyrics View is first
- [ ] Y2: hold Centre in an album's track list opens the track menu (no track starts)
- [ ] iPod: Select+Play toggles the lyrics page
- [ ] Album art shows for the 21 albums with accented/non-Latin names
      (`tests/library/check_library.py` lists them; the card copy writes NFC names)
- [ ] Cover flow speed with the whole library (first cover cache build)
- [ ] Clock and battery widgets (the simulators have no real clock/battery)
- [ ] Y2: each volume press (screen on, any screen) is a step you can hear, same size as with the screen off
- [ ] Y2: Home → FM Radio plays (headphones in: the cable is the aerial); the wheel tunes, the signal meter moves, Stereo shows on strong stations
- [ ] Y2 FM: held Next seeks to the next station; Centre adds a favourite; Prev/Next go between favourites; Play/Pause mutes; volume works
- [ ] Y2 FM: the local stations you couldn't get before (compare Force Mono on/off); favourites still there after a restart
- [ ] Battery percentage matches Android's, turns green on the charger and red at 15%
- [ ] Now Playing → View Album with the whole library: the right album, the song selected
- [ ] Y2 Bluetooth playback while on the lyrics page
