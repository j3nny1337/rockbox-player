#!/bin/zsh
# Run every test. Usage: tests/run_all.sh [--quick] [--no-library] [--no-build] [--no-device]
#   --quick       skip the UI tests
#   --no-library  skip the audit of ~/Music/Library
#   --no-build    don't rebuild the simulators first
#   --no-device   skip the Y2 device build and firmware package (tools/y2fw)
# The quick checks run first; then the UI tests (both devices in parallel),
# the Y2 device build, theme validation and the library audit run at the same
# time, each into its own log, printed in a fixed order when all are done.
source ${0:A:h}/../tools/env.sh
cd $RBP_ROOT
quick=0 lib=1 build=1 device=1
for a in "$@"; do case $a in --quick) quick=1;; --no-library) lib=0;; --no-build) build=0;; --no-device) device=0;; esac; done
[ -x $PY ] || tools/setup.sh
t0=$SECONDS
typeset -A result
typeset -a order
run() { local name=$1; shift; echo "\n######## $name"; if "$@"; then result[$name]=PASS; else result[$name]=FAIL; fi; order+=$name; }

[ $build = 1 ] && run "build simulators" tools/build_sims.sh
run "C unit tests (lyrics both trees, Y2 volume steps)" tests/unit/run.sh
run "tools unit tests" $PY -I tests/static/test_tools.py
run "iPod/Y2 parity" $PY -I tests/static/check_parity.py

# the parallel part
logdir=$(mktemp -d)
# stop the background jobs if the run is interrupted
trap 'rm -rf $logdir' EXIT
trap 'kill ${bg_pid[@]} 2>/dev/null; pkill -KILL -f "rockbox-player/tests/.work/.*/root" 2>/dev/null; exit 130' INT TERM
# background jobs, by number (names have spaces and brackets)
typeset -a bg_name bg_pid bg_log
start_job() {
  local n=$(( ${#bg_name} + 1 ))
  bg_name[$n]=$1; shift
  bg_log[$n]=$logdir/$n.log
  "$@" > ${bg_log[$n]} 2>&1 &
  local job=$!            # (zsh doesn't expand $! straight into an array element)
  bg_pid[$n]=$job
}
# fonts are generated (not in git); make them before anything reads the theme
ls themes/y2/.rockbox/fonts/*.fnt >/dev/null 2>&1 || tools/theme/build_y2_fonts.sh
[ $quick = 0 ] && start_job "UI tests (both devices)" $PY -I tests/ui/run_ui.py
if [ $device = 1 ]; then
  if [ -d $Y2_TOOLCHAINS/android-ndk-r10e ] && [ -f $Y2_OFFICIAL_ROM ]; then
    # lower priority: the simulators' timing matters more than the build's
    start_job "Y2 device build + firmware package" nice -n 10 tools/y2fw/build_rom.sh
  else
    echo "\n######## Y2 device build: SKIPPED (no toolchains or official rom_y2.zip; see docs/Y2_FIRMWARE.md)"
  fi
fi
[ $lib = 1 ] && start_job "library audit" $PY -I tests/library/check_library.py
for (( n = 1; n <= ${#bg_name}; n++ )); do
  wait ${bg_pid[$n]}; rc=$?
  echo "\n######## ${bg_name[$n]}"
  cat ${bg_log[$n]}
  if [ $rc = 0 ]; then result[${bg_name[$n]}]=PASS; else result[${bg_name[$n]}]=FAIL; fi
  order+=${bg_name[$n]}
done

# checkwps runs inside the UI tests' disks, which they rebuild: after them
run "theme validation (checkwps)" tests/static/check_themes.sh

echo "\n######## summary ($(( SECONDS - t0 ))s)"
fail=0
for k in $order; do echo "${result[$k]}  $k"; [ ${result[$k]} = FAIL ] && fail=1; done
exit $fail
