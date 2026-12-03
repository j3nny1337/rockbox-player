# Changelog

## v1.6 — 2026-12-03 — power button, battery life, 64 MB, playback fixes (plugin API 278)

- Y2: the power button: pressed twice quickly, play/pause; three times, the
  next track; with the screen on or off (Android still turns the screen on
  and off with each press). Read from the kernel's input device next to
  Android (powerkey-android.c); the package gives Rockbox the input group
  (/system/etc/permissions/rockbox-input.xml).
- Tuner: the screen stays on while it's open (a screen wake lock shared with
  the lyrics view; released when any plugin exits); it no longer comes back
  black after the screen was off (it redraws when the screen returns). The
  recorder redraws then too, and ignores the power button's play/pause.
- Plugin API 277 (keep_screen_on for plugins).
- Cover flow: an album with a track whose path is longer than Rockbox's
  260-byte limit opened to the "update the database" prompt, again and
  again (Three Cheers for Sweet Revenge: track 17's path on the Y2 was 271
  bytes). The card copy now shortens such names on the card (dropping the
  "Artist - Album - " the folder already says, with the .lrc/.jpg), and the
  cover flow skips a track it can't read instead of losing the whole list.
- Y2: 64 MB for Rockbox (was 32): 20-36 MB FLACs filled the playback buffer
  with one track. Plugin API 278 (plugins are built for the memory size).
- Playback: an album could stop at a track change with no art and no sound
  (Slayyyter, BEAT UP CHANEL$ -> CANNIBALISM!; Joni Mitchell, Carey -> Blue):
  the next track's album art got no room in the full buffer, and art loads
  before audio, so the track never got its audio. The track that has to play
  now goes on without its art. Track loading logs to the Y2 log.
- Y2 battery: V2.5's boot-route broker ran Android's `content` command (a Java
  VM each time) three times a second for as long as the Y2 was on: about a
  third of the CPU, screen on or off. It now reads the request files first
  and asks only when a request is waiting (and once a minute anyway).
- Y2 battery: MediaTek's preloadfiles.sh was restarted by Android every 5 s
  for as long as the Y2 was on ("oneshot" misplaced in init.project.rc); the
  package's version does the same work and then sleeps.

## v1.5 — 2026-12-02 — tuner, recorder, playback wake lock (plugin API 276)

- Y2: guitar tuner (Home > Tuner). Listens through the Y2's microphone and
  shows the nearest string, how many cents off, and a meter; the tile turns
  green within 5 cents. Wheel: tuning (Standard, Drop D, Half step down,
  DADGAD, Open G, Open D, Drop C, Chromatic); Prev/Next: A4 430-450 Hz.
  Styled like the FM screen; the big light font gains the note letters
  (Cantarell Light).
- Y2: recorder (Home > Recorder). Records the built-in microphone, or a
  wired headset's microphone when one is plugged in, to 44.1 kHz mono WAV
  files in Recordings on the card (titled "Recording 2 Dec 09:41", so they
  play back like any track). Centre/Play records, pauses and resumes; the
  wheel sets the gain (0 to +30 dB); Menu saves. A level meter with peak
  hold and a "Too loud" warning, the time recorded and the space left. Stops
  and saves by itself when the card or the battery runs low. Left alone
  without recording, it closes the microphone after five minutes.
- Y2: a microphone helper app (org.rockbox.y2mic, a system app in the
  package) records for Rockbox, which can't hold the permission itself, and
  says which microphone Android uses; plugin API 276 adds the microphone.
- Tuner: the home menu shows it with a music note.
- USB microphones (e.g. a Blue Yeti) can't work: the Y2's USB port doesn't
  act as a host (no power, nothing detected), and its kernel has no USB
  audio driver.
- Y2: playback holds a wake lock while playing (and a minute after it stops),
  so a track change with the screen off can't freeze half way (Blue: Carey
  into Blue stopped with no art); playback events go to the Y2 log.
- Y2: the FM radio powers the receiver down when Rockbox restarts (after a
  USB unplug), and resets a receiver left on, so the radio doesn't lose its
  signal after a restart.
- Tests: tuner and recorder UI scenarios (simulated microphone; the saved
  WAV is checked).
- Repo: published on GitHub with the two Rockbox source branches; the
  personal genre map moved to $RB_DATA (an example stays), GPL-2.0 LICENSE.

## v1.4.1 — 2026-12-01 — plugin API 275

- Y2: plugin API 275. The FM input adds two functions in the middle of the
  plugin interface; plugins from before it are smaller, so the size check
  alone would have let them load misaligned under the new core (between a
  reflash and `y2.py update`). Now they are refused as incompatible.

## v1.4 — 2026-12-01 — Y2 FM radio in Rockbox

- Y2: Rockbox's own FM radio replaces MediaTek's app (Home > FM Radio). The
  wheel tunes, Prev/Next go through your favourites (held: seek to the next
  station), Centre adds/removes a favourite (no naming, saved at once, kept in
  frequency order), held Centre opens the radio menu, Play/Pause mutes the
  radio (it used to toggle the music behind MediaTek's app), Back leaves with
  the radio playing. US region (87.9-107.9 MHz, 200 kHz steps).
- New FM screen in the Adwaitapod style: the frequency on a tile where the
  album art goes, station/favourite, stereo/mono, a signal meter, and the
  dial position on the slider (themes/ipod/*.fms, scaled for the Y2; the
  light font gets a drawn '.').
- Reception: the receiver gets US 75 us de-emphasis, the headphone aerial
  is selected explicitly, seek stops at weaker stations than MediaTek's,
  Force Mono in the menu for weak ones.
- Driver: MediaTek MT6627 through /dev/fm (ioctls taken from the firmware's
  libfmmt6627.so), audio through MediaTek's FM MediaPlayer; the package gives
  Rockbox the media group for /dev/fm. Logs to the Y2 log.
- Radio volume uses whole Android steps too.
- Tests: fm_radio UI scenario (tune, favourite, seek, favourites, mute, menu,
  restart); driver/package/theme checks.

## v1.3.2 — 2026-12-01 — Y2 FM radio

- Fix (Y2): FM radio did nothing. V2.5's launcher tries the stock Innioasis
  FM screen first (com.innioasis.y2/com.innioasis.y1.fm.FMMainActivity); it
  exists, so it was picked, but it isn't exported (the stock app runs as the
  system user), so Android refused to start it from Rockbox, after a 250 ms
  delay where the error only reached the log. Rockbox now starts MediaTek's
  FM app (com.mediatek.FMRadio, in the firmware, startable by any app)
  directly and logs the result ("FMRadio:native start" in the Y2 log); the
  old launcher stays as the fallback. The firmware build checks both
  manifests (tools/y2fw/axml.py), so a different base image can't silently
  break it again.
- card_sync: card names compared in NFC (macOS lists FAT names as NFD:
  --delete would have removed 309 files with accented/Korean names).

## v1.3.1 — 2026-12-01 — Y2 volume buttons

- Fix (Y2): the volume buttons seemed to work only with the screen off. Awake,
  a press moved Rockbox's volume 1 dB of 99, which the Android side turns
  into a linear fine gain inside one of Android's 15 stream steps: ~1%, too
  small to hear, so only every ~7th press changed anything. Each press now
  moves a whole stream step (as Android does with the screen off), on every
  screen. Android's step count is read from the installed app (RockboxPCM's
  maxstreamvolume); C unit test against the Java arithmetic.
- Library: Armand Hammer – Snakes & Ladders added; leroy – status update
  music got its small covers, genre and lyrics; artist photos for both.

## v1.3 — 2026-11-30 — battery percentage, View Album, newest-first year sort

- Both themes show the battery as a percentage (status bar, Now Playing,
  lockscreen): white, green while charging, red at 15% or less. The icons
  next to it moved left; the menu title is a little narrower. The iPod's .sbs
  is now kept in themes/ipod too (copy it with the .wps).
- Now Playing menu: View Album opens the playing song's album in the cover
  flow with its track list open and the song selected. Back shows its cover,
  Back again returns to Now Playing. Y2: right under Toggle Lyrics View;
  iPod: a context_wps action (config/ipod.cfg, replaces Pitch).
- Cover flow: sorting by Year puts the newest albums first (same-year albums
  by artist, then name). "Year order" now only applies to Artist + Year.
- iPod: context_wps entries must match a whole name ("View Album" used to
  also match "View Album Art").
- Simulator (Y2 tree): battery level was always 0-1% (integer division).
- Tests: view_album, year_sort scenarios; battery percentage checks.

## v1.2 — 2026-11-30 — Y2 playback stall, cover flow, Now Playing, faster tests

- Fix (Y2): playback could stall at the next track (title shown, no album art,
  no sound until skipping back and forth), e.g. Tinashe's Popstar at the
  20 s interlude after Twentyfive Eight. The Y2 build gave Rockbox 8 MB for
  everything (7.25 MB block: fonts, theme, cover flow and the playback
  buffer), less than one ~20 MB FLAC; Rockbox kept retrying the next track
  while the big one buffered. Now 32 MB (Y2 tools/configure). Plugin API 274
  on the Y2, so plugins built for the 8 MB core (still unpacked on a player
  after a reflash) are refused instead of crashing PictureFlow.
- Fix (both): album art that finished loading after Now Playing first drew
  stayed missing until the next full redraw; Now Playing now redraws when it
  arrives.
- Y2: the volume buttons work on every screen (cover flow, setting values,
  prompts, quick screen), not only Now Playing and lists.
- Y2: no more "Scroll to Start" hint flashing on the home screen at every
  select or play/pause (theme: build_y2_theme.sh).
- Tests about 3x faster (both devices in parallel, shots taken as soon as they
  match, device build and audits alongside); big_track_transition plays a
  track larger than the old buffer into an interlude (fails at 8 MB);
  volume_everywhere; parity builds the Y2 theme with the real script.
- Cover flow: changing the sort order applies at once. PictureFlow used to
  refuse ("Wait for cache") until every cover had been cached, which on a big
  library took minutes and restarted on every visit; it now re-sorts and
  restarts the background pass in the new order, skipping cached covers.
- Cover flow: picking a track in an album's track list plays it and opens Now
  Playing (PictureFlow's WPS integration now defaults to "via track list").
- Now Playing: a quick double press of the centre button toggles the lyrics
  view (a single press keeps its job: Y2 play/pause, iPod browse, ~0.35 s
  later than before).
- The lyrics view keeps the screen on while it shows a playing track's
  lyrics (Y2: an Android screen wake lock through JNI, APK unchanged; iPod:
  the backlight timer is held).
- Home menu: stops at its top and bottom (no wrap from Albums to the bottom);
  while something plays, Now Playing is its first item.
- `y2.py update`: after a reflash, copies the firmware's changed plugins,
  theme files and settings onto the Y2 (V2.5 unpacks them only once).
- Tests: UI scenarios sort_order, lyrics_awake (iPod), home_no_wrap,
  now_playing_first, centre_double; simulator logs backlight changes and
  takes "double <key>".
- Y2: option lists run top to bottom like the iPod's (`list order: ascending`;
  Rockbox only does that by default on players flagged as having a scroll
  wheel). Affects e.g. PictureFlow's "Sort albums by" and Volume.
- `y2.py settings`: brings the Y2's settings up to date with this repo, keeping
  the player's own (volume etc.). Needed because a reflash doesn't: V2.5 only
  unpacks its resources and our config.cfg when their version marker changes,
  so a player keeps the settings and theme files of its first install.
  `y2.py check` now flags auto update on and settings that differ.
- Fix (Y2): database auto update is off again, as in V2.5. With it on, a
  player booted without the card saved an empty database, and with a full
  database the update at every start took Rockbox down within 20 seconds
  (black screen from V2.5's relaunch guard). The database is built once with
  Initialize Now + restart. The device check refuses a config with it on.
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
