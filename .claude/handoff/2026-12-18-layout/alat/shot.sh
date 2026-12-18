#!/bin/bash
# usage: shot.sh -> measures heights (heights.json), regenerates, screenshots every site/*.html at its board size into shots/
# Chrome's headless window is at least 500px wide, so phone boards render inside a 390px (or 360px) iframe and get cropped.
cd "$(dirname "$0")"; mkdir -p shots
C="google-chrome --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files --virtual-time-budget=3000"
width() { case $1 in HP*) echo ${PW:-390};; PC*) echo 1440;; A4*) echo 794;; *) echo 1360;; esac; }
fixed() { case $1 in *Unit) case $1 in HP*) echo 844;; PC*) echo 900;; *) echo 768;; esac;; A4*) echo 1123;; *) echo "";; esac; }
harness() { # $1 page, $2 width, $3 height -> site/_h.html
  echo "<html><body style=\"margin:0\"><iframe id=f src=\"$1\" style=\"border:0;display:block;width:$2px;height:$3px\"></iframe><script>f.onload=()=>setTimeout(()=>{const a=f.contentDocument.querySelector('.app,.a4');document.body.setAttribute('data-h',Math.ceil(a.getBoundingClientRect().height))},400)</script></body></html>" > site/_h.html; }
echo "{" > heights.tmp
for f in site/*.html; do n=$(basename $f .html); [[ $n == _* ]] && continue; w=$(width $n)
  if [ -z "$(fixed $n)" ]; then harness $n.html $w 900
    h=$($C --window-size=$((w<500?500:w)),900 --dump-dom file://$PWD/site/_h.html 2>/dev/null | grep -o 'data-h="[0-9]*"' | grep -o '[0-9]*')
    echo "\"$n\": $h," >> heights.tmp; fi
done
sed -i '$ s/,$//' heights.tmp; echo "}" >> heights.tmp; [ -z "$PW" ] && mv heights.tmp heights.json || mv heights.tmp heights_$PW.json
[ -z "$PW" ] && python3 gen.py
for f in site/*.html; do n=$(basename $f .html); [[ $n == _* ]] && continue; [ -n "$PW" ] && [[ $n != HP* ]] && continue
  w=$(width $n); h=$(fixed $n); [ -z "$h" ] && h=$(python3 -c "import json;print(json.load(open('heights${PW:+_$PW}.json'))['$n'])")
  harness $n.html $w $h; out=shots/$n${PW:+_$PW}.png
  $C --window-size=$((w<500?500:w)),$h --screenshot=$PWD/$out file://$PWD/site/_h.html >/dev/null 2>&1
  [ $w -lt 500 ] && python3 -c "from PIL import Image;im=Image.open('$out');im.crop((0,0,$w,$h)).save('$out')"
done; rm -f site/_h.html; cat heights${PW:+_$PW}.json
