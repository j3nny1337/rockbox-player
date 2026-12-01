# Y2 firmware: building `rom_y2.zip`

On the Y2, Rockbox is built into the Android system image, so the only way to
install our build is a whole firmware package. Ours is the **official Rockbox Y2
V2.5 package with two files swapped**:

| File in the system image | What it holds | Ours |
|---|---|---|
| `/system/lib/librockbox.so` | the Rockbox core (skin engine, lyrics, menus) | replaced whole |
| `/system/lib/libmisc.so` | resource zip: plugins, language files, themes | official zip, with the files our changes affect replaced (pictureflow, properties, all `.lng`, `voicestrings.zip`, `rockbox-info.txt`) |

`libmisc.so` also carries the setup a new player needs, so the first boot is
already finished (V2.5 unpacks the zip into `/sdcard/.rockbox` before it
decides whether to write its own default settings, and it keeps a config.cfg
it didn't generate):

| Added to `libmisc.so` | From |
|---|---|
| Adwaitapod 480x360 theme, icons, fonts | `themes/y2/.rockbox` (+ the original download's non-font files) |
| `config.cfg` | `tools/y2fw/device_config.py`: `config/y2.cfg` + V2.5's storage/system defaults + database auto update off |
| artist photos, genre tiles | `$RB_DATA/pictureflow` |
| `rockbox-player-build.txt` | which build this is (`tools/y2/y2.py check` reads it) |

Database auto update stays **off**, as in V2.5. v1.1 turned it on so the first
boot could build the database by itself (`apps/tagcache.c`, both trees, still
there for players that have it on). On the Y2 that went wrong twice: booted
without the card, it built and saved an empty database; and with a full
database, the update that starts with every boot took Rockbox down within
20 seconds, so V2.5's relaunch guard held a black screen. The simulator, with
the same 14,253-file library, doesn't crash, so the device check
(`check_runtime.py`) refuses a shipped config with auto update on. Build the
database once: Initialize Now, then restart.

Everything else is byte-identical to the official release: boot images,
partition files, every other system file, and `Rockbox.apk` with its
signature. Android 4.4 loads a built-in app's native code from `/system/lib`,
not from inside the APK, so the APK doesn't need to change.

## Why a delta and not a plain build

The Y2 project assembles its release APK and resource zip through a chain of
patch scripts on top of earlier builds, so a plain source build isn't exactly
what they tested. Instead, both the unmodified V2.5 source and our branch are
built with the same toolchain; the files that differ between those two builds
are exactly what our commits change, and only those go onto the official files.
The unmodified build reproduces the official core to 16 bytes (the build-date
string), which confirms the toolchain and source match.

## Build

```sh
tools/y2fw/build_rom.sh          # both native builds + package, about 3 minutes
# -> dist/y2-v2.5-lyrics-coverflow-<commit>/rom_y2.zip, MANIFEST.json, SHA256SUMS.txt
```

`tests/run_all.sh` runs this too (skip with `--no-device`).

`make_rom.py` refuses to build if the official package's SHA-256 is wrong, if
the official core doesn't match the unmodified build, if a codec changed
(codecs live in `/system/lib` too and would need swapping), or if the shipped
config.cfg names a theme/font/icon file the package doesn't contain. It runs
e2fsck on the new image, reads both files back from the final sparse image,
and keeps the official timestamps, so the same source always gives the same
`rom_y2.zip`.

Last, `check_runtime.py` checks the package against a model of the player:
every path the core, the plugins, `config.cfg` and the skins use must resolve
where V2.5 actually puts files (`/sdcard/.rockbox`, not the simulator's layout).
See docs/TESTING.md.

## Inputs (paths in `tools/env.sh`)

| | Where | Notes |
|---|---|---|
| `Y2_TREE` | `~/Developer/y2-rockbox-src/rockbox-y2-v25` | branch `lyrics-coverflow-v2.5` (worktree of the Y2 Rockbox repo) |
| `Y2_VANILLA_TREE` | `~/Developer/y2-rockbox-src/rockbox-y2-v25-vanilla` | branch `v2.5-vanilla-build`: V2.5 source + the host-NDK configure fix |
| `Y2_OFFICIAL_ROM` | `~/Developer/y2-rockbox-src/v2.5-dl/rom_y2.zip` | [V2.5 release](https://github.com/SPYCEMAGIC/Y2-Rockbox/releases/tag/v0.2.5-beta), SHA-256 `bbdd139a…bee9a` |
| `Y2_TOOLCHAINS` | `~/Developer/y2-rbox-toolchains` | see below |

The V2.5 source came from `Y2-Rockbox-V2.5-Source.zip` on the release page
(submodule commit `573485e9`). It differs from the Beta V2 base of our v1.0 only
in version strings and the dark default theme, so v1.0 applied unchanged.

### Toolchains (macOS, Apple silicon)

| | Download | Unpacked to |
|---|---|---|
| NDK r10e | `dl.google.com/android/repository/android-ndk-r10e-darwin-x86_64.zip` (SHA-1 `6be8598e…1294`) | `android-ndk-r10e/` |
| SDK build-tools 19.1 | `…/repository/build-tools_r19.1-macosx.zip` | `sdk/build-tools/19.1.0/` |
| Android 4.4 platform | `…/repository/android-19_r04.zip` | `sdk/platforms/android-19/` |
| JDK 8 | Azul Zulu 8 for macOS aarch64 (tar.gz) | `zulu8.*-macosx_aarch64/` |
| e2fsprogs | `brew install e2fsprogs` | `/opt/homebrew/opt/e2fsprogs` |

The NDK and build-tools are x86_64 and run under Rosetta.

## Memory

The Y2 target is configured with 32 MB (`tools/configure`, target 201; V2.5
uses 8). Rockbox allocates one static block of that size minus 768 KB for
fonts, the theme, plugins' buffers and the playback buffer; at 8 MB that block
was smaller than a single ~20 MB FLAC, and playback could stall at the next
track. Plugins are built against the memory size, so the Y2's plugin API
version is 274: a plugin built for the 8 MB core is refused ("incompatible")
rather than crashing. After flashing a firmware from before this change, run
`tools/y2/y2.py update` before opening the cover flow.

## FM radio

Rockbox's own radio screen drives the MediaTek MT6627 receiver
(`firmware/target/hosted/android/radio-android.c`, `CONFIG_TUNER MT6627`):

- **Tuning** through `/dev/fm` with MediaTek's ioctls (`_IOWR(0xf5, nr, ptr)`,
  the numbers compiled into `/system/lib/libfmmt6627.so`; frequencies in
  100 kHz units, `struct fm_tune_parm` = err, band, space, hilo, u16 freq).
- **Audio** through MediaTek's FM player: an Android `MediaPlayer` on
  `MEDIATEK://MEDIAPLAYER_PLAYERTYPE_FM` (what MediaTek's FM app does), on the
  music stream, so the volume buttons work as for music.
- **Access**: `/dev/fm` is `0660 system:media`. The package adds
  `/system/etc/permissions/rockbox-fm.xml`, which gives the system apps holding
  `SET_TIME` (Rockbox is one) the `media` group, like `ACCESS_MTK_MMHW` does
  for MediaTek's app. It takes effect from the first boot after flashing.
- **De-emphasis**: `/system/etc/fmr/mt6627_fm_cust.cfg` is set to 75 µs (US);
  MediaTek ships 50 µs (China), which sounds harsh on US stations.
- **Seek** stops at -95 dBm (`TUNED_RSSI`), lower than MediaTek's own seek, so
  weak local stations aren't skipped; the screen's signal meter shows the rest.
  Force Mono (radio menu) cuts the hiss on weak stations.
- **Log**: power-up, the audio player and every seek stop go to the Y2 log
  (`FMRadio:native ...` in `y2_rockbox_v99_runtime_completion_marker.txt`).

Checked only on the simulator so far; on the device, confirm and adjust in
`radio-android.c` if needed: the stereo flag's value (`FM_GET_IS_STEREO`), the
mono/stereo and antenna values, the signal scale (`MT6627_RSSI_MIN/MAX`) and
the seek threshold. The Y2 runs adb as root (`ro.secure=0`), so with Android's
platform tools these can be tried live (`adb shell`).

Controls: wheel tunes; Prev/Next go through the favourites, held they seek;
Centre makes the station a favourite (or not); held Centre is the radio menu;
Play/Pause mutes; Back leaves with the radio playing, held Back lists the
favourites. Favourites are saved in `/.rockbox/fmpresets/favourites.fmr`.

## Installing it

**A reflash replaces the core, not the setup.** V2.5 unpacks `libmisc.so` into
`/sdcard/.rockbox` only when its resource marker is missing or outdated (the
marker version is in the APK, which we don't change), and the install keeps
internal storage despite the Updater's warning (seen on hardware, 2026-11-30).
So a player keeps the theme files, pictureflow images and `config.cfg` of its
first install; core fixes apply, setup changes don't. `tools/y2/y2.py settings`
brings the settings up to date; a theme change needs the files copied the same
way (or a fresh install after deleting `.rockbox`).

`tools/y2/y2.py guide` (docs/INSTALL.md). The write itself is done by the
Innioasis Y2 Install Tool, like the official package. Like any V2.5 install it
erases internal storage (settings, `.rockbox`), not the microSD. To go back,
install the official `rom_y2.zip` the same way.

Not yet tried on hardware: whether Updater CE / the Install Tool accept a
`rom_y2.zip` whose hash isn't in their catalogue (the macOS hand-off asks you
to pick the file, which suggests it does).
