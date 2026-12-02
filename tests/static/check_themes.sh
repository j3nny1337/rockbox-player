#!/bin/zsh
# Validate the iPod and Y2 skins with each tree's checkwps (rebuilt first),
# run inside the device's test disk so fonts and bitmaps resolve.
source ${0:A:h}/../../tools/env.sh
rc=0
check() {  # name tree tool disk
  local name=$1 tree=$2 tool=$3 disk=$4
  (cd $tree/build-checkwps && make -j8 >/dev/null 2>&1) || { echo "FAIL [$name] checkwps build"; rc=1; return; }
  if [ ! -d $disk/.rockbox ]; then echo "SKIP [$name] no test disk (run tests/ui/simctl.py setup $name)"; return; fi
  local exts=(wps sbs); [ $name = y2 ] && exts+=(fms)    # the FM screen: Y2 only
  for f in $exts; do
    out=$(cd $disk && $tree/build-checkwps/$tool .rockbox/wps/adwaitapod_dark_simplified.$f 2>&1)
    if echo "$out" | grep -qi "parsed OK"; then echo "PASS [$name] checkwps $f"
    else echo "$out" | grep -v Translated | tail -4; echo "FAIL [$name] checkwps $f"; rc=1; fi
  done
}
check ipod $IPOD_TREE checkwps.ipodvideo $RBP_ROOT/tests/.work/ipod/root
check y2   $Y2_TREE   checkwps.android  $RBP_ROOT/tests/.work/y2/root
exit $rc
