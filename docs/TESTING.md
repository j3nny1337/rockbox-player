# Tests

Run everything with `tests/run_all.sh` (≈18 minutes; `--quick` skips the UI
tests, `--no-library` skips the library audit, `--no-build` skips rebuilding,
`--no-device` skips the Y2 device build).
Each suite can also be run on its own (commands below). Nothing here opens a
window or plays sound: the simulators run headless.

## 1. Lyrics unit tests — `tests/unit/run.sh`

The real `skin_lyrics.c` from **each** tree, compiled on the Mac against small
stand-ins (`tests/unit/shim/`) with AddressSanitizer and UBSan.

| Area | Cases |
|---|---|
| Timing | current/previous/next line, before first line, after last, time formats `mm:ss`, `.x`, `.xx`, `.xxx`, `:xx`, minutes > 9 |
| Structure | several stamps on one line, unsorted files, `[offset:+/-]`, metadata tags ignored |
| Translations | `[tr:en]` pairing, untranslated lines, translations of multi-stamp lines, same stamps *without* `[tr:]` stay separate lines, empty translation not paired |
| Not shown | unsynced (all stamps equal), no `.lrc`, no stamps, no track |
| Text | UTF-8 BOM, Latin-1 lines decoded, CRLF, trimming, enhanced-LRC word stamps removed, `<3` kept, blank line = gap |
| Limits | 700 lines (512 kept), 1500-character line |
| Reload | new track loads its own file |
| Wrapping | fits on one row, balanced two-row split, second row cut with `...`, CJK (no spaces) split, single-row `...`, translation wraps on its own |
| Helpers | `%yd` ellipsis, `%yf` fits, `%yr` rows, tiny buffers |
| View | toggle flips and asks for a redraw |

## 2. Tools unit tests — `tests/static/test_tools.py`

Theme scaling rules (boxes, `-`, negative sizes, edges stay adjacent, children
still fit, `%xl` with a sprite count vs a position, setting bars, fonts renamed,
comments untouched), sprite strips scaled per frame, magenta → alpha, font file
write/read round trip (incl. 32-bit offsets and missing glyphs), path
sanitising, the PictureFlow image name hash, Android sparse images (RAW / FILL /
DONT_CARE, round trip, a changed block inside a skipped region is written),
the resource-zip patcher (order, dates, modes kept; added entries), the card
copy (FAT-safe names, track and `.lrc` stay paired, NFC, nothing re-copied on
a second run, interrupted copies cleaned up, `--delete`, case collisions
refused) and the shipped Y2 config (V2.5 keeps it, auto update on, every
setting name exists).

## 3. Parity — `tests/static/check_parity.py`

- `skin_lyrics.c/.h` identical in both trees
- 34 feature markers present in both trees (tags, menu entries, browse modes,
  genre cache and its validation, themed track list, Back/Menu handling,
  skin diagnostics, simulator test hooks)
- `themes/y2` is exactly what the build script makes from the current iPod theme
- prints the list of intentional differences

## 4. UI tests — `tests/ui/run_ui.py`

Both simulators, headless, on a generated library (`tests/fixtures/make_fixtures.py`:
4 albums — Latin, Korean/Japanese, a very long title; lyrics plain, translated,
CJK, long, repeated stamps, unsynced; one artist without a photo). The database
is built by the simulator itself. The Y2 boots with the exact `config.cfg` the
firmware ships (`tools/y2fw/device_config.py`), with only the storage paths
changed for the test disk. Screens are compared with reviewed references
in `tests/ui/golden/<device>/` (clock, battery, elapsed time and scrolling text
masked); the simulator log must show no skin errors, and playback must start.

| Scenario | Checks |
|---|---|
| home | Albums / Artists / Genre on the home screen, theme widgets |
| albums | cover flow opens; next cover; flip to themed track list; scroll; hold → track menu; Back closes menu; Back flips to the same album; Back → home with nothing playing |
| artists | photos + "N albums"; select → that artist's albums; Back → same artist; artist without a photo |
| genres | genre tiles + counts; select → its albums; Back → same genre |
| playback | play from the track list; Now Playing; lyrics page; next track shows Korean + English; track without lyrics shows song info; lyrics off again |
| wps_menu | Now Playing menu contains Toggle Lyrics View; Back returns |
| lyrics_wrap | long line wraps to two rows with `...` |
| lyrics_cjk | Korean tags, Japanese lyrics + translation |
| long_titles | cover flow and Now Playing with very long names (cut with `...`) |
| first_boot | a new player: no database, no cover caches, auto update on → the database builds and commits by itself without a restart; Albums cover flow then matches the `albums` reference |

Commands:

```sh
$PY -I tests/ui/run_ui.py                       # both devices
$PY -I tests/ui/run_ui.py --device y2 --only playback
$PY -I tests/ui/run_ui.py --no-setup            # reuse the last test disk (faster)
$PY -I tests/ui/run_ui.py --only albums --update  # new references: review them!
$PY -I tests/ui/simctl.py start y2; $PY -I tests/ui/simctl.py keys y2 Down Return -o /tmp/s.png
```

Failures leave `actual`, `expected` and `diff` images in `tests/.work/ui-failures/`.
When a change is intended, regenerate with `--update`, look at every new image,
and commit them with the change.

Simulator limitation: the real Y2 sends Centre only on release, or as a repeat
when held. The test pipe's `centrehold` reproduces that for lists; on Now
Playing the tests open the menu with a held Menu key instead (also mapped by
the Y2), so long-Centre there is on the hardware checklist (docs/INSTALL.md).

## 5. Theme validation — `tests/static/check_themes.sh`

Both skins (`.wps`, `.sbs`) through each tree's `checkwps`, inside the device's
test disk (run the UI tests or `simctl.py setup` first).

## 6. Library audit — `tests/library/check_library.py`

On `~/Music/Library`: both art sizes for every album (name, size, baseline
JPEG), `.lrc` encoding/sync/translations, genre tiles, artist photos, and every
character in lyrics and tags present in both players' fonts. Failures are
things that would break on the device; warnings are listed for review.

## 7. Y2 device build — `tools/y2fw/build_rom.sh`

Builds the real Y2 core and resources (NDK r10e, not the simulator), then the
firmware package. Catches code that only compiles in the simulator. Checks:
the unmodified V2.5 build matches the official core, codecs unchanged, e2fsck
on the new system image, read-back of the swapped files. See docs/Y2_FIRMWARE.md.


### Device model — `tools/y2fw/check_runtime.py` (runs at the end of every build)

The simulator keeps plugins and resources in different places from the Y2, so a
path can pass every UI test and fail on the player. v1.1 did exactly that: the
cover-flow entries opened PictureFlow from the app's data directory, which V2.5
no longer fills ("Can't open /data/.../pictureflow.rock").

This check models the player instead: where the V2.5 app unpacks `libmisc.so`
(and the viewers it copies on the next boot), and how the core maps `/.rockbox`
paths, both read from the V2.5 source so the model can't drift silently. It then
resolves every resource path compiled into the core and every plugin, every
file `config.cfg` names, and every image and font the selected skins load. It
fails on any path that doesn't resolve on the player (or only from the second
boot) unless the official V2.5 package has the same gap, and on anything that
would make the app unpack `libmisc.so` on every boot or replace the shipped
`config.cfg`. A failing package is moved to the Trash. Unit tests
(`test_check_runtime`) replay the v1.1 bug and each kind of failure.

Not covered: paths assembled at run time from settings, button timing and
anything else that needs the hardware (docs/INSTALL.md checklist).
