#!/bin/zsh
# Build fmprobe for the Y2 with the NDK toolchain the Rockbox device build makes.
source ${0:A:h}/../../env.sh
TC=$Y2_TREE/build-android/android-toolchain
arch -x86_64 $TC/bin/arm-linux-androideabi-gcc -O2 -std=gnu99 -Wall -march=armv7-a -mfloat-abi=softfp \
  -fPIE -pie --sysroot=$TC/sysroot ${0:A:h}/fmprobe.c -o ${1:-${0:A:h}/fmprobe}
