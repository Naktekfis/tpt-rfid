#!/bin/bash
# usage: shot.sh -> screenshots every site/*.html at its board size into shots/; tall boards (HP*, PCRingkasan, PCKredit) are measured first.
cd "$(dirname "$0")"; mkdir -p shots; : > heights.new
for f in site/*.html; do n=$(basename $f .html); w=1360; h=768
  [[ $n == PC* ]] && { w=1440; h=900; }; [[ $n == HP* ]] && { w=390; h=844; }
  if [[ $n == HP* || $n == PCRingkasan || $n == PCKredit ]]; then
    m=$(google-chrome --headless=new --disable-gpu --window-size=$w,$h --virtual-time-budget=1500 --run-all-compositor-stages-before-draw \
      --dump-dom "file://$PWD/$f?measure" 2>/dev/null | grep -o 'data-h="[0-9]*"' | grep -o '[0-9]*')
    [[ -n $m ]] && { (( m > h )) || [[ $n == PCKredit ]]; } && h=$m; echo "$n $h" >> heights.new
  fi
  google-chrome --headless=new --disable-gpu --hide-scrollbars --window-size=$w,$h --virtual-time-budget=1500 --screenshot=$PWD/shots/$n.png file://$PWD/$f 2>/dev/null >/dev/null
  [[ $n == HP* ]] && { sed "s/width: 390px/width: 360px/" $f > site/_360.html; google-chrome --headless=new --disable-gpu --hide-scrollbars --window-size=360,$h --virtual-time-budget=1500 --screenshot=$PWD/shots/$n-360.png file://$PWD/site/_360.html; rm site/_360.html; } 2>/dev/null >/dev/null
done; mv heights.new heights.txt; cat heights.txt; ls shots
