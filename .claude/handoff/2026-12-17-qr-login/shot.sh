#!/bin/bash
# usage: shot.sh -> screenshots every site/*.html at its board size into shots/
cd "$(dirname "$0")"; mkdir -p shots
for f in site/*.html; do n=$(basename $f .html); w=1360; h=768; [[ $n == HP* ]] && { w=390; h=${HPH:-844}; }
  google-chrome --headless=new --disable-gpu --hide-scrollbars --window-size=$w,$h --virtual-time-budget=2000 --screenshot=$PWD/shots/$n.png file://$PWD/$f 2>/dev/null >/dev/null
done; ls shots
