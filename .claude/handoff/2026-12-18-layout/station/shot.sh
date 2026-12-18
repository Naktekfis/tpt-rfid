#!/bin/bash
# usage: shot.sh -> shots/<Board>.png at board size; phones also at 360 (and measured: content height printed).
cd "$(dirname "$0")"; mkdir -p shots
C="google-chrome --headless=new --disable-gpu --hide-scrollbars --virtual-time-budget=1500"
for f in site/R2*.html; do n=$(basename $f .html); w=1360; h=768
  if [[ $n == R2HP* ]]; then w=390; h=844
    for W in 390 360; do sed "s/width: 390px; height: [0-9]*px; overflow: hidden/width: ${W}px/" $f > site/_m.html
      m=$($C --window-size=$W,844 --dump-dom "file://$PWD/site/_m.html" 2>/dev/null | grep -o 'data-h="[0-9]*"' | grep -o '[0-9]*'); echo "$n@$W content=$m"
      H=$(( m > 844 ? m : 844 )); $C --window-size=$W,$H --screenshot=$PWD/shots/${n}$([[ $W == 360 ]] && echo _360).png file://$PWD/site/_m.html >/dev/null 2>&1
    done; rm site/_m.html; continue; fi
  $C --window-size=$w,$h --screenshot=$PWD/shots/$n.png file://$PWD/$f >/dev/null 2>&1
done; ls shots
