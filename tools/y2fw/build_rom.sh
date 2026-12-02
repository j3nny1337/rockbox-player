#!/bin/zsh
# Build the Y2 firmware package: both native builds (unmodified V2.5 and ours),
# then rom_y2.zip = official V2.5 with our core and changed resources swapped
# in, plus the setup a new player needs (so nothing has to be copied by hand):
#   - the Adwaitapod 480x360 theme and fonts
#   - config.cfg (tools/y2fw/device_config.py): theme on, database auto update
#   - artist photos and genre tiles ($RB_DATA/pictureflow)
#
#   tools/y2fw/build_rom.sh [OUT_DIR]     (default dist/y2-v2.5-lyrics-coverflow-<version>)
set -euo pipefail
source ${0:A:h}/../env.sh
ver=$(git -C $Y2_TREE describe --tags --always --dirty 2>/dev/null || echo dev)
OUT=${1:-$RBP_ROOT/dist/y2-v2.5-lyrics-coverflow-$ver}
THEME=$RBP_ROOT/themes/y2/.rockbox

# fonts are built locally (not in git)
missing=0
for f in $(grep -ho '[0-9]*-[A-Za-z-]*\.fnt' $THEME/wps/*.wps $THEME/wps/*.sbs $THEME/wps/*.fms $RBP_ROOT/config/y2.cfg | sort -u); do
  [ -s $THEME/fonts/$f ] || missing=1
done
if [ $missing = 1 ]; then
  echo "== building the Y2 fonts"
  $RBP_ROOT/tools/theme/build_y2_fonts.sh
fi

echo "== native build: unmodified V2.5 ($Y2_VANILLA_TREE)"
${0:A:h}/build_native.sh $Y2_VANILLA_TREE
echo "== native build: ours ($Y2_TREE @ $ver)"
${0:A:h}/build_native.sh $Y2_TREE
echo "== microphone helper app (the tuner)"
${0:A:h}/y2mic/build.sh

stage=$(mktemp -d)
trap 'rm -rf $stage' EXIT
mkdir -p $stage/rockbox
# the original download's non-font files (e.g. the viewers .icons), then the Y2 theme
rsync -a --exclude 'fonts/' --exclude '.DS_Store' --exclude '._*' $ADW_THEME/.rockbox/ $stage/rockbox/
rsync -a --exclude '.DS_Store' --exclude '._*' $THEME/ $stage/rockbox/
$PY -I ${0:A:h}/device_config.py --tree $Y2_TREE -o $stage/config.cfg
# lets tools/y2/y2.py check tell our firmware from the official one
print -r -- "rockbox-player $(git -C $RBP_ROOT describe --tags --always --dirty) / Y2 tree $ver, built $(date +%Y-%m-%d)" \
  > $stage/rockbox/rockbox-player-build.txt

echo "== firmware package"
$PY -I ${0:A:h}/make_rom.py --official $Y2_OFFICIAL_ROM --vanilla $Y2_VANILLA_TREE/build-android \
  --ours $Y2_TREE/build-android --out $OUT --label "Rockbox Y2 V2.5 + lyrics/cover-flow ($ver)" \
  --rockbox-dir $stage/rockbox --config $stage/config.cfg --pictureflow $RB_DATA/pictureflow
echo "== device model: every resource path resolves where V2.5 puts files on the player"
if ! $PY -I ${0:A:h}/check_runtime.py --rom $OUT/rom_y2.zip --baseline $Y2_OFFICIAL_ROM --tree $Y2_TREE; then
  /usr/bin/trash $OUT     # don't leave a package that would fail on the player
  echo "FAIL firmware package removed: see above"
  exit 1
fi
echo "PASS firmware package: $OUT/rom_y2.zip"
