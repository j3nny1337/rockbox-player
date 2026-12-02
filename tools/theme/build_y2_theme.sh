#!/bin/zsh
# Build the 480x360 Adwaitapod (with our lyrics/song-info edits) for the Y2
# from the iPod's 320x240 one.  Output: themes/y2/.rockbox (fonts: build_y2_fonts.sh)
set -e
source ${0:A:h}/../env.sh
# build_y2_theme.sh [OUT]   (default themes/y2; the parity test builds into a temp dir)
OUT=${1:-$RBP_ROOT/themes/y2}
$PY -I ${0:A:h}/themescale.py $ADW_THEME $OUT adwaitapod_dark_simplified 1.5 \
  --wps $RBP_ROOT/themes/ipod/adwaitapod_dark_simplified.wps \
  --sbs $RBP_ROOT/themes/ipod/adwaitapod_dark_simplified.sbs \
  --fms $RBP_ROOT/themes/ipod/adwaitapod_dark_simplified.fms \
  --sub '%St(backlight on button hold)::%St(battery display)' \
  --sub 'setting,brightness)::setting,volume)' \
  --sub '%?mh<|%Vd(ScrollReminder)%?mp<::%?mh<|%?mp<'
# the FM screen's rounded tile (the album art's size and corner radius, 1.5x)
$PY -I ${0:A:h}/fm_tile.py $OUT/.rockbox/wps/adwaitapod_dark_simplified/FmTile.bmp 240 12
# The Y2 has no hold switch ("backlight on button hold" doesn't exist there;
# "battery display" is never "off", which keeps the normal lockscreen branch)
# and no Rockbox brightness control.
# The home screen drew the lockscreen's "Scroll to Start" hint (a finger on
# the wheel) under the menu list on every redraw; on the Y2 it flashed up
# whenever something was selected or play/pause pressed. No hold switch on
# the Y2, so it isn't drawn there at all.
