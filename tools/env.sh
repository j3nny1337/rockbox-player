# Paths used by the tools and tests. Source this file; override any variable
# in the environment first if things live elsewhere.
RBP_ROOT=${RBP_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]:-${(%):-%x}}")/.." && pwd)}
: ${IPOD_TREE:=$HOME/Developer/rockbox}
: ${Y2_TREE:=$HOME/Developer/y2-rockbox-src/Y2-Rockbox/11_rockbox_android/rockbox-y1}
: ${ADW_THEME:=$HOME/Downloads/adwaitapod_dark_simplified}   # original 320x240 theme download
: ${MUSIC_LIBRARY:=$HOME/Music/Library}
: ${RB_DATA:=$HOME/Music/Rockbox}                             # pictureflow images, art manifests
: ${FONT_SRC:=$HOME/Developer/y2-rockbox-src/fonts-dl}        # Cantarell + Noto Sans CJK sources
: ${FAKE_ANDROID:=$HOME/Developer/y2-rockbox-src/fake-android} # stub SDK/NDK for the Y2 simulator
: ${PY:=$RBP_ROOT/.venv/bin/python}
export RBP_ROOT IPOD_TREE Y2_TREE ADW_THEME MUSIC_LIBRARY RB_DATA FONT_SRC FAKE_ANDROID PY
