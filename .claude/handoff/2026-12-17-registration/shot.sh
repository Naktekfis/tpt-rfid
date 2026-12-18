#!/bin/bash
# usage: shot.sh  -> measures heights, writes heights.txt, regenerates, screenshots
set -e
cd "$(dirname "$0")"
: > heights.txt
for f in site/*NM*.html site/*Mhs*.html; do
  n=$(basename $f .html); w=1360; [[ $n == HP* ]] && w=390
  cp $f /tmp/claude-1000/s/832270527708/scratchpad/nm/site/_m.html
  echo '<script>document.body.setAttribute("data-h", Math.ceil(document.body.getBoundingClientRect().height))</script>' >> site/_m.html
  h=$(google-chrome --headless=new --disable-gpu --window-size=$w,800 --virtual-time-budget=2000 --dump-dom file://$PWD/site/_m.html 2>/dev/null | grep -o 'data-h="[0-9]*"' | grep -o '[0-9]*')
  echo "$n $h" >> heights.txt
done
cat heights.txt
python3 gen.py
while read n h; do w=1360; [[ $n == HP* ]] && w=390
  google-chrome --headless=new --disable-gpu --hide-scrollbars --window-size=$w,$h --virtual-time-budget=2000 --screenshot=$PWD/$n.png file://$PWD/site/$n.html 2>/dev/null >/dev/null
done < heights.txt
