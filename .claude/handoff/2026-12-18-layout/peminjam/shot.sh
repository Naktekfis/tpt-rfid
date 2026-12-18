#!/bin/bash
# usage: shot.sh -> screenshots every site/*.html at its board size into shots/ (phones at 390 and 360, plus 390 with 130% text)
cd "$(dirname "$0")"; mkdir -p shots
for f in site/R2*.html; do n=$(basename $f .html); h=$(python3 -c "import json;print(json.load(open('heights.json'))['$n'])")
  case $n in R2St*) ws="1360";; R2PC*) ws="1440";; *) ws="390 360 t130";; esac
  for w in $ws; do sfx=""; u=""; ww=$w; [[ $w == 360 ]] && sfx="-360"; [[ $w == t130 ]] && { sfx="-t130"; u="#t130"; ww=390; }
    google-chrome --headless=new --disable-gpu --hide-scrollbars --window-size=$ww,$h --virtual-time-budget=3000 --force-prefers-reduced-motion --screenshot=$PWD/shots/$n$sfx.png "file://$PWD/$f$u" 2>/dev/null >/dev/null
  done
done; ls shots | wc -l
