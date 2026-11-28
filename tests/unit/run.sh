#!/bin/zsh
# Build and run the host unit tests against each tree's skin_lyrics.c
source ${0:A:h}/../../tools/env.sh
H=${0:A:h}; rc=0
for tree in $IPOD_TREE $Y2_TREE; do
  name=${${tree:#*y2*}:+ipod}; name=${name:-y2}
  out=$H/../.work/test_lyrics_$name; mkdir -p ${out:h}
  # compile a copy, so the module's sibling headers are the shims
  src=$out.src; rm -rf $src; mkdir -p $src
  cp $tree/apps/gui/skin_engine/skin_lyrics.[ch] $src/
  if ! cc -std=gnu99 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
        -I$H/shim -I$src $H/test_lyrics.c $src/skin_lyrics.c -o $out 2>&1; then
    echo "FAIL [$name] unit tests: build failed"; rc=1; continue
  fi
  if res=$($out 2>&1); then echo "PASS [$name] lyrics unit tests: ${res##*$'\n'}"
  else echo "$res"; echo "FAIL [$name] lyrics unit tests"; rc=1; fi
done
exit $rc
