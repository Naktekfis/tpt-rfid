#!/bin/bash
# usage: shot.sh [width] -> screenshots every site/*.html at its board size into shots/ (HP at 390, or the given width)
cd "$(dirname "$0")"; mkdir -p shots; W=${1:-390}
for f in site/*.html; do n=$(basename $f .html); w=1440; h=1000; sfx=""
  [[ $n == HP* ]] && { w=$W; h=844; [[ $W != 390 ]] && sfx="-$W"; }
  [[ $n == PC* && $W != 390 ]] && continue
  google-chrome --headless=new --disable-gpu --hide-scrollbars --window-size=$w,$h --virtual-time-budget=4000 --screenshot=$PWD/shots/$n$sfx.png file://$PWD/$f 2>/dev/null >/dev/null
done; ls shots
