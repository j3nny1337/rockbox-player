# Paths used by the tools and tests. Source this file; override any variable
# in the environment first if things live elsewhere.
RBP_ROOT=${RBP_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]:-${(%):-%x}}")/.." && pwd)}
: ${IPOD_TREE:=$HOME/Developer/rockbox}
: ${Y2_TREE:=$HOME/Developer/y2-rockbox-src/rockbox-y2-v25}                 # our branch on V2.5 (lyrics-coverflow-v2.5)
: ${Y2_VANILLA_TREE:=$HOME/Developer/y2-rockbox-src/rockbox-y2-v25-vanilla}  # unmodified V2.5, for the firmware delta
: ${Y2_OFFICIAL_ROM:=$HOME/Developer/y2-rockbox-src/v2.5-dl/rom_y2.zip}      # official Rockbox Y2 V2.5 package
: ${ADW_THEME:=$HOME/Downloads/adwaitapod_dark_simplified}   # original 320x240 theme download
: ${MUSIC_LIBRARY:=$HOME/Music/Library}
: ${RB_DATA:=$HOME/Music/Rockbox}                             # pictureflow images, art manifests
: ${FONT_SRC:=$HOME/Developer/y2-rockbox-src/fonts-dl}        # Cantarell + Noto Sans CJK sources
: ${FAKE_ANDROID:=$HOME/Developer/y2-rockbox-src/fake-android} # stub SDK/NDK for the Y2 simulator
: ${Y2_TOOLCHAINS:=$HOME/Developer/y2-rbox-toolchains}  # NDK r10e, SDK 19, JDK 8 for the device build
: ${PY:=$RBP_ROOT/.venv/bin/python}
export RBP_ROOT Y2_TOOLCHAINS Y2_VANILLA_TREE Y2_OFFICIAL_ROM IPOD_TREE Y2_TREE ADW_THEME MUSIC_LIBRARY RB_DATA FONT_SRC FAKE_ANDROID PY
