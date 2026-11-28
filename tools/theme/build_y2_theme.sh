#!/bin/zsh
# Build the 480x360 Adwaitapod (with our lyrics/song-info edits) for the Y2
# from the iPod's 320x240 one.  Output: themes/y2/.rockbox (fonts: build_y2_fonts.sh)
set -e
source ${0:A:h}/../env.sh
$PY -I ${0:A:h}/themescale.py $ADW_THEME $RBP_ROOT/themes/y2 adwaitapod_dark_simplified 1.5 \
  --wps $RBP_ROOT/themes/ipod/adwaitapod_dark_simplified.wps \
  --sub '%St(backlight on button hold)::%St(battery display)' \
  --sub 'setting,brightness)::setting,volume)'
# The Y2 has no hold switch ("backlight on button hold" doesn't exist there;
# "battery display" is never "off", which keeps the normal lockscreen branch)
# and no Rockbox brightness control.
