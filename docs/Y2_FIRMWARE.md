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
| SDK build-tools 28.0.3 | `…/repository/build-tools_r28.0.3-macosx.zip` (SHA-1 `f8c333a2…cd83a`) | `sdk/build-tools/28.0.3/` (the zip's `android-9/`, renamed) |
| Android 4.4 platform | `…/repository/android-19_r04.zip` | `sdk/platforms/android-19/` |
| JDK 8 | Azul Zulu 8 for macOS aarch64 (tar.gz) | `zulu8.*-macosx_aarch64/` |
| e2fsprogs | `brew install e2fsprogs` | `/opt/homebrew/opt/e2fsprogs` |

The NDK and build-tools are x86_64 and run under Rosetta. 19.1's `aapt` and
`zipalign` are 32-bit, which macOS no longer runs: the microphone helper app
takes those two from 28.0.3 (and `dx` from 19.1, for dex files Android 4.4
reads).

Fonts (`$FONT_SRC`): besides Cantarell Regular/Bold and Noto Sans CJK, the
tuner's note names come from **Cantarell Light**: GNOME's
`cantarell-fonts-0.303.1.tar.xz` (SHA-256 `f9463a06…530411`,
`prebuilt/Cantarell-VF.otf`), cut to weight 300 with
`python -m fontTools.varLib.instancer Cantarell-VF.otf wght=300 -o Cantarell-Light.otf`.

## Memory

The Y2 target is configured with 64 MB (`tools/configure`, target 201; V2.5
uses 8, we used 32 until v1.6). Rockbox allocates one static block of that
size minus 768 KB for fonts, the theme, plugins' buffers and the playback
buffer. At 8 MB that block was smaller than a single ~20 MB FLAC; at 32 MB a
27 MB track filled it, the next track's album art got no room, and since art
loads before audio the next track never got its audio (fixed in playback.c
too: the track that has to play goes on without its art). The Y2 has about
970 MB of RAM. Plugins are built against the memory size, so the Y2's plugin
API version goes up with it (274: 32 MB, 278: 64 MB): a plugin built for
another size is refused ("incompatible") rather than crashing. After flashing
a firmware from before a change, run `tools/y2/y2.py update` before opening
the cover flow.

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
  `/system/etc/permissions/rockbox-fm.xml`, which gives the apps holding
  `BLUETOOTH` (Rockbox and a few built-in apps) the `media` group. Only a
  built-in permission's group mapping survives Android's saved package
  settings: `SET_TIME` isn't granted to Rockbox, and `MODIFY_AUDIO_SETTINGS`'s
  mapping is replaced from the second boot on.
- **De-emphasis**: `/system/etc/fmr/mt6627_fm_cust.cfg` is set to 75 µs (US);
  MediaTek ships 50 µs (China), which sounds harsh on US stations.
- **Seek** stops where the signal is at least -80 dBm (`TUNED_RSSI`) and a
  peak against its neighbours ±100 kHz (adjacent stations bleed in at -65 to
  -75); measured on the Y2 with the headphones as the aerial. Force Mono
  (radio menu) cuts the hiss on weak stations; the chip never reports stereo.
- **Log**: power-up, the audio player and every seek stop go to the Y2 log
  (`FMRadio:native ...` in `y2_rockbox_v99_runtime_completion_marker.txt`).

The Y2 runs adb as root (`ro.secure=0`): `tools/y2fw/fmprobe` reads the
chip's signal per frequency live.

Controls: the wheel seeks; Prev/Next go through the favourites, held they
tune in steps; Centre makes the station a favourite (or not); held Centre is
the radio menu; Play/Pause mutes; Back leaves with the radio playing, held
Back lists the favourites. Favourites are saved in
`/.rockbox/fmpresets/favourites.fmr`.

## Guitar tuner

Home > Tuner (`apps/plugins/tuner.c`): the microphone's pitch (YIN, 16 kHz,
a new estimate every 32 ms, the median of the last five), shown as the
nearest string of the tuning, or the nearest note in Chromatic, with how many
cents off. The wheel picks the tuning (Standard, Drop D, Half step down,
DADGAD, Open G, Open D, Drop C, Chromatic), Prev/Next the reference A4
(430-450 Hz), Menu leaves; both are remembered (`tuner.cfg`). Music pauses
while it's open and resumes after.

**The microphone.** Rockbox.apk ships unchanged and has no `RECORD_AUDIO`, so
a small helper app records instead: `org.rockbox.y2mic`
(`tools/y2fw/y2mic`, built by `y2mic/build.sh`, installed by the package as
`/system/app/RockboxMic.apk`). Its content provider hands the core
(`mic-android.c`, `app_mic.h`, plugin API 276) the read end of a pipe of
16-bit mono PCM; closing it stops the recording. It answers only `org.rockbox`
(and adb's shell/root). The helper is signed with a local key made on first
build (`~/.config/rockbox-player/y2mic.keystore`): keep it, or a later
helper won't install over this one except by reflashing.

The Y2's microphone hears a 440 Hz tone at exactly 440.0 Hz; it's quiet
(room noise about -61 dBFS), so the tuner gates on the level above the room.
The simulator's microphone plays `/sim_mic.raw` from its disk (the UI test
writes guitar tones there).

## Recorder

Home > Recorder (`apps/plugins/recorder.c`): the microphone (`app_mic.h`) at
44.1 kHz mono, written as WAV to `Recordings/` on the card
(`/storage/sdcard1`, else internal storage), named by date and time, with a
LIST/INFO title so Now Playing shows "Recording 2 Dec 09:41". The header's
sizes are rewritten every 5 s, so a recording cut short (battery, crash)
still plays. Android records from a wired headset's microphone when one is
plugged in; the helper's `content://org.rockbox.y2mic/input` type says
which ("headset"/"builtin"). Software gain 0..+30 dB in 3 dB steps (the
built-in microphone is quiet). The tuner and the recorder share their look
(`apps/plugins/lib/adw_screen.c`).

The screen state isn't known to plugins on the Y2 (no Rockbox backlight
control), so instead of closing the microphone when the screen goes off,
the recorder closes it after five minutes without a press while not
recording. While recording, Android's audio input keeps the CPU awake.

USB microphones don't work: the Y2's USB-C port is device-only (it never
supplies power or switches to host for a cable that does so on a Mac), and
the kernel (3.4.67) has no `snd-usb-audio`.

## Power button

Pressed twice quickly (each release to the next press within 0.5 s), the
power button plays or pauses; three times, it skips to the next track; a press
held longer than 0.7 s doesn't count (that's Android's power menu). Android
keeps the power key from apps, so `powerkey-android.c` reads it from the
kernel (`/dev/input/event*`, the device with `KEY_POWER`) on a thread of its
own, next to Android, which still turns the screen on and off with each
press. The timing is `power-multipress.h` (host-tested in tests/unit). The
actions go into the button queue as a headset's play/pause and next keys,
tagged with button data `0x504b` so the recorder can ignore them. The input
devices are `0660 root:input`: `/system/etc/permissions/rockbox-input.xml`
gives the input group to BLUETOOTH holders, as `rockbox-fm.xml` does the
media group (it takes effect after a reboot). A short wake lock covers the
counting when a press comes in from sleep.

## System fixes

- `/system/xbin/preloadfiles.sh`: MediaTek's script copies preloaded media
  once, but `init.project.rc` puts its `oneshot` under the `on` trigger, so
  init restarted it every 5 seconds forever (a shell, a failed mkdir and
  property changes each time, whenever the Y2 was awake). The package's
  version does the same and then sleeps. make_rom takes the official script
  from the image, checks its hash and appends our ending (the repo holds
  only our change); replaced files keep the official permissions (it stays
  executable).

- `/system/etc/y2_boot_route_broker.sh`: V2.5's route guard
  (`/sbin/y2v40routeguard.sh`) runs its `poll` every second for as long as
  the Y2 is on, and each poll ran `content query` three times. `content`
  starts a Java VM, so that was about a third of the CPU, screen on or off,
  playing or not (measured: 31% busy while playing with the screen off; the
  running processes accounted for a seventh of it). The provider
  (`Y2BootRouteProvider`) keeps each mailbox in a SharedPreferences file
  written with `commit()`, so the package's version reads
  `/data/data/org.rockbox/shared_prefs/{y2_usb_cleanup_ipc,y2_clock_ipc,
  y2_boot_route_ipc}.xml` with shell built-ins and queries only the mailbox
  holding `<string name="kind">request</string>` (and all three once a
  minute). make_rom applies this to the official script at build time,
  after checking its hash.

## Playback wake lock

Rockbox holds no wake lock of its own, and with the screen off Android's
audio output keeps the CPU awake only while it plays (it lets go ~3 s after
it stops). If Rockbox's PCM ran dry at a track change, the Y2 could suspend
with Rockbox frozen mid handover: the next title, no art, no sound until a
skip. `pcm-android.c` holds a partial wake lock while the PCM plays and for a
minute after it stops (made over JNI; Rockbox.apk already has `WAKE_LOCK`).
Track changes, a next track that isn't ready at a handover and PCM
starts/stops ("ran dry") go to the Y2 log as `Playback: ...`.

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
