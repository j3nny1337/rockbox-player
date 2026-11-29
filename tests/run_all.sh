#!/bin/zsh
# Run every test. Usage: tests/run_all.sh [--quick] [--no-library] [--no-build] [--no-device]
#   --quick       skip the UI tests (about 12 minutes for both devices)
#   --no-library  skip the audit of ~/Music/Library
#   --no-build    don't rebuild the simulators first
#   --no-device   skip the Y2 device build and firmware package (tools/y2fw)
source ${0:A:h}/../tools/env.sh
cd $RBP_ROOT
quick=0 lib=1 build=1 device=1
for a in "$@"; do case $a in --quick) quick=1;; --no-library) lib=0;; --no-build) build=0;; --no-device) device=0;; esac; done
[ -x $PY ] || tools/setup.sh
typeset -A result
run() { local name=$1; shift; echo "\n######## $name"; if "$@"; then result[$name]=PASS; else result[$name]=FAIL; fi; }
[ $build = 1 ] && run "build simulators" tools/build_sims.sh
run "lyrics unit tests (C, both trees)" tests/unit/run.sh
run "tools unit tests" $PY -I tests/static/test_tools.py
run "iPod/Y2 parity" $PY -I tests/static/check_parity.py
[ $quick = 0 ] && run "UI tests (both devices)" $PY -I tests/ui/run_ui.py
run "theme validation (checkwps)" tests/static/check_themes.sh
if [ $device = 1 ]; then
  if [ -d $Y2_TOOLCHAINS/android-ndk-r10e ] && [ -f $Y2_OFFICIAL_ROM ]; then
    run "Y2 device build + firmware package" tools/y2fw/build_rom.sh
  else
    echo "\n######## Y2 device build: SKIPPED (no toolchains or official rom_y2.zip; see docs/Y2_FIRMWARE.md)"
  fi
fi
[ $lib = 1 ] && run "library audit" $PY -I tests/library/check_library.py
echo "\n######## summary"
fail=0
for k in ${(k)result}; do echo "${result[$k]}  $k"; [ ${result[$k]} = FAIL ] && fail=1; done
exit $fail
