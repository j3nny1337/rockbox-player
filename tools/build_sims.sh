#!/bin/zsh
# Build and install both simulators (and their theme checkers).
# The Y2 tree's games have no Y2 key maps and fail to build: make -k, then
# check that what we need was built.
source ${0:A:h}/env.sh
rc=0
echo "== iPod simulator"
( cd $IPOD_TREE/build-sim && make -j8 >/tmp/rbp-ipod-build.log 2>&1 && make install >>/tmp/rbp-ipod-build.log 2>&1 ) \
  || { tail -20 /tmp/rbp-ipod-build.log; echo "FAIL iPod build (log: /tmp/rbp-ipod-build.log)"; rc=1; }
echo "== Y2 simulator"
( cd $Y2_TREE/build-sim && make -k -j8 >/tmp/rbp-y2-build.log 2>&1; make -k install >>/tmp/rbp-y2-build.log 2>&1 )
for f in $Y2_TREE/build-sim/rockboxui $Y2_TREE/build-sim/apps/plugins/pictureflow/pictureflow.rock; do
  [ -x $f ] || [ -f $f ] || { echo "FAIL Y2 build: missing $f (log: /tmp/rbp-y2-build.log)"; rc=1; }
done
grep -E "^/.*(skin_|pictureflow|onplay|root_menu|settings_list|button-sdl|system-sdl|lcd-common).*error:" /tmp/rbp-y2-build.log \
  && { echo "FAIL Y2 build: errors in our files"; rc=1; }
for t in $IPOD_TREE $Y2_TREE; do (cd $t/build-checkwps && make -j8 >/dev/null 2>&1) || { echo "FAIL checkwps build in $t"; rc=1; }; done
[ $rc = 0 ] && echo "PASS builds"
exit $rc
