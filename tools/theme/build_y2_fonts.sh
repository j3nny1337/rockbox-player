#!/bin/zsh
# Make the theme's fonts at 1.5x for the Y2 (into themes/y2/.rockbox/fonts).
# Latin from Cantarell, CJK from Noto Sans CJK, anything else upscaled.
set -e
source ${0:A:h}/../env.sh
F=$ADW_THEME/.rockbox/fonts; O=$RBP_ROOT/themes/y2/.rockbox/fonts; D=$FONT_SRC
mkdir -p $O
H=${0:A:h}
fs() { $PY -I $H/fntscale.py "$@"; }
fs $F/16-Cantarell-Regular.fnt $O/24-Cantarell-Regular.fnt 1.5 --primary $D/Cantarell-Regular.ttf &
fs $F/18-Cantarell-Regular.fnt $O/27-Cantarell-Regular.fnt 1.5 --primary $D/Cantarell-Regular.ttf --fallback $D/NotoSansCJKjp-Regular.otf &
fs $F/18-Cantarell-Regular-Padded.fnt $O/27-Cantarell-Regular-Padded.fnt 1.5 --primary $D/Cantarell-Regular.ttf --fallback $D/NotoSansCJKjp-Regular.otf &
fs $F/18-Cantarell-Bold.fnt $O/27-Cantarell-Bold.fnt 1.5 --primary $D/Cantarell-Bold.ttf --fallback $D/NotoSansCJKjp-Bold.otf &
fs $F/20-Cantarell-Regular.fnt $O/30-Cantarell-Regular.fnt 1.5 --primary $D/Cantarell-Regular.ttf --fallback $D/NotoSansCJKjp-Regular.otf &
fs $F/20-Cantarell-Bold.fnt $O/30-Cantarell-Bold.fnt 1.5 --primary $D/Cantarell-Bold.ttf --fallback $D/NotoSansCJKjp-Bold.otf &
# '.' for the FM frequency; note names for the tuner from Cantarell Light
# (GNOME's Cantarell-VF.otf at weight 300, see docs/Y2_FIRMWARE.md)
fs $F/66-Cantarell-Light.fnt $O/99-Cantarell-Light.fnt 1.5 --draw-period \
   --add-from $D/Cantarell-Light.otf --add "ABCDEFG#b-" &
fs $F/150-Adwaitapod-Icons.fnt $O/225-Adwaitapod-Icons.fnt 1.5 &
fs $F/1-Cantarell-Regular.fnt $O/2-Cantarell-Regular.fnt 1.5 &
wait
echo "fonts in $O"
