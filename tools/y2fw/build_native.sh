#!/bin/zsh
# Build the Y2's native Rockbox parts on macOS: librockbox.so (the core) and
# rockbox.zip (plugins, language files, default resources).
#
#   tools/y2fw/build_native.sh [TREE] [BUILD_DIR]
#
# TREE defaults to $Y2_TREE, BUILD_DIR to $TREE/build-android. Needs the
# toolchains in $Y2_TOOLCHAINS (NDK r10e for macOS, SDK build-tools 19.1.0,
# platform android-19, JDK 8); the NDK's x86_64 tools run under Rosetta.
set -euo pipefail
source ${0:A:h}/../env.sh
TREE=${1:-$Y2_TREE}
BUILD=${2:-$TREE/build-android}
TC=$Y2_TOOLCHAINS
export JAVA_HOME=$(echo $TC/zulu8*-macosx_aarch64/Contents/Home)
export ANDROID_SDK_PATH=$TC/sdk ANDROID_NDK_PATH=$TC/android-ndk-r10e
export PATH=$JAVA_HOME/bin:$ANDROID_SDK_PATH/build-tools/19.1.0:$PATH
for p in $JAVA_HOME/bin/javac $ANDROID_SDK_PATH/platforms/android-19/android.jar $ANDROID_NDK_PATH/build/tools/make-standalone-toolchain.sh; do
  [ -e $p ] || { echo "missing $p (see docs/Y2_FIRMWARE.md)"; exit 2; }
done
mkdir -p $BUILD
cd $BUILD
# (re)configure when there is no Makefile or tools/configure changed since
# (e.g. the memory size): the settings are compiled in, so rebuild from clean
# (or the target's config header: its features decide the language strings)
if [ ! -f Makefile ] || [ $TREE/tools/configure -nt Makefile ] || [ $TREE/firmware/export/config/android.h -nt Makefile ]; then
  [ -f Makefile ] && { echo "tools/configure or the target config changed: reconfiguring and rebuilding from clean"; make clean >/dev/null 2>&1 || true; }
  # 201 = Innioasis Y2 (Android), then the 480x360 screen size
  printf '201\n480\n360\n' | $TREE/tools/configure > configure.log 2>&1 || { tail -20 configure.log; exit 1; }
fi
grep -Eq '^#define LCD_WIDTH[[:space:]]+480$' autoconf.h
grep -Eq '^#define LCD_HEIGHT[[:space:]]+360$' autoconf.h
# the configured memory size must be the one tools/configure gives the Y2
want=$(awk '/^ *201\|android\)/{f=1} f&&/memory=/{sub(/.*memory=/,""); print $1; exit}' $TREE/tools/configure)
have=$(sed -n 's/^export MEMORYSIZE=//p' Makefile)
[ "$want" = "$have" ] || { echo "FAIL configured MEMORYSIZE=$have, tools/configure says $want"; exit 1; }
make -j8 > make.log 2>&1 || { grep -E 'error|Error' make.log | head -20; echo "FAIL make (log: $BUILD/make.log)"; exit 1; }
make zip > zip.log 2>&1 || { tail -20 zip.log; echo "FAIL make zip"; exit 1; }
ls -l $BUILD/librockbox.so $BUILD/rockbox.zip
