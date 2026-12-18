# usage: (password on stdin line 1) bash run.sh  ; CONFIGS env: "name|args;name|args"
read -r PW
trap 'echo "$PW" | sudo -S -p "" systemctl start tpt-rfid; echo service: $(systemctl is-active tpt-rfid)' EXIT
echo "$PW" | sudo -S -p "" systemctl stop tpt-rfid || exit 1
sleep 1
cd /tmp/rmt01probe
IFS=';' read -ra CS <<< "$CONFIGS"
for c in "${CS[@]}"; do
  name=${c%%|*}; a=${c#*|}
  echo "=== $name: $a"
  ~/tpt-rfid/.venv/bin/python scripts/rmt01_probe.py /dev/rfid-uhf-1 $a --stats --duration ${DUR:-40} --json /tmp/rmt01probe/$name.json 2>&1 | grep -E "set 0x|FAILED|error|Traceback|no tags" 
done
