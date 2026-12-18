#!/usr/bin/env bash
# Old name kept for one release: autostart files installed before the
# station rename still point here. Remove after the next install.sh run.
exec "$(dirname "$0")/station.sh" "$@"
