#!/bin/zsh
# Build the Y2's microphone helper (org.rockbox.y2mic, see AndroidManifest.xml)
# into tools/y2fw/y2mic/build/y2mic.apk, with the same toolchains as
# build_native.sh plus build-tools 28.0.3 (docs/Y2_FIRMWARE.md). Signed with a local key, made on first use and kept out of
# the repo: $Y2MIC_KEYSTORE (default ~/.config/rockbox-player/y2mic.keystore).
# Keep that file: an update signed with another key won't replace an installed
# helper (a reflash of /system does).
set -euo pipefail
source ${0:A:h}/../../env.sh
HERE=${0:A:h}
TC=$Y2_TOOLCHAINS
export JAVA_HOME=$(echo $TC/zulu8*-macosx_aarch64/Contents/Home)
BT=$TC/sdk/build-tools/19.1.0      # dx: dex files Android 4.4 reads
BT28=$TC/sdk/build-tools/28.0.3    # aapt, zipalign: 19.1's are 32-bit, which macOS no longer runs
JAR=$TC/sdk/platforms/android-19/android.jar
KS=${Y2MIC_KEYSTORE:-$HOME/.config/rockbox-player/y2mic.keystore}
PW=rockbox-y2mic      # a local signing key for a helper, not a secret
OUT=$HERE/build
rm -rf $OUT; mkdir -p $OUT/classes
if [ ! -f $KS ]; then
  mkdir -p ${KS:h}
  $JAVA_HOME/bin/keytool -genkeypair -keystore $KS -storepass $PW -keypass $PW \
    -alias y2mic -keyalg RSA -keysize 2048 -validity 20000 \
    -dname "CN=Rockbox Y2 microphone helper" >/dev/null 2>&1
  echo "made signing key $KS"
fi
$JAVA_HOME/bin/javac -nowarn -source 1.7 -target 1.7 -bootclasspath $JAR \
  -d $OUT/classes $(find $HERE/src -name '*.java') 2>&1 | grep -v '^warning' || true
PATH=$JAVA_HOME/bin:$PATH $BT/dx --dex --output=$OUT/classes.dex $OUT/classes
$BT28/aapt package -f -M $HERE/AndroidManifest.xml -I $JAR -F $OUT/unsigned.apk
(cd $OUT && $BT28/aapt add unsigned.apk classes.dex >/dev/null)
$JAVA_HOME/bin/jarsigner -sigalg SHA1withRSA -digestalg SHA1 -keystore $KS \
  -storepass $PW -keypass $PW $OUT/unsigned.apk y2mic >/dev/null
$BT28/zipalign -f 4 $OUT/unsigned.apk $OUT/y2mic.apk
rm -rf $OUT/classes $OUT/unsigned.apk $OUT/classes.dex
ls -l $OUT/y2mic.apk
