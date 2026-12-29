#!/usr/bin/env bash
# Open the app full-screen once the local server answers.
# Started from ~/.config/autostart/tpt-rfid-station.desktop at desktop login.
set -u

URL="${TPT_RFID_URL:-http://127.0.0.1:5000/station}"
# The app's instance/ folder as this host sees it. On the mini PC, where only
# this script is copied, set TPT_RFID_INSTANCE (deploy/minipc/README.md).
INSTANCE="${TPT_RFID_INSTANCE:-$(dirname "$0")/../../instance}"
EXIT_REQUEST="$INSTANCE/exit-desktop.request" # routes/station_routes.py

# Wait up to ~2 minutes for gunicorn (first boot on microSD is slow).
for _ in $(seq 1 120); do
    if curl -fs -o /dev/null "$URL"; then
        break
    fi
    sleep 1
done

# Screen off after 1 hour without touch/mouse input; a tap wakes it. No X
# screensaver (it would only draw a blank window over the station).
xset s off || true
xset s noblank || true
xset +dpms || true
xset dpms 0 0 3600 || true

# Experiment mode keeps the screen on: poll the station state every 30 s.
(
    on=0
    while sleep 30; do
        if curl -fs "${URL%/station}/api/station/state" | grep -q '"experiment_mode": *true'; then
            [ "$on" = 1 ] || { xset -dpms; xset dpms force on; on=1; } || true
        elif [ "$on" = 1 ]; then
            xset +dpms || true
            on=0
        fi
    done
) &

# Hide the mouse cursor if unclutter is installed.
if command -v unclutter >/dev/null; then
    unclutter -idle 0.5 -root &
fi

# Onboard on-screen keyboard for the desktop only (e.g. the WiFi password
# dialog): it pops up on GTK text fields. Chromium runs with
# --disable-renderer-accessibility so it never shows over the station (the app has
# its own NIM/PIN pads, and no Alt+F4 key there), and it never shrinks the
# work area (that pushed the station off screen on 2026-11-30).
if command -v onboard >/dev/null; then
    gsettings set org.gnome.desktop.interface toolkit-accessibility true || true
    gsettings set org.onboard.auto-show enabled true || true
    gsettings set org.onboard.window docking-enabled true || true
    gsettings set org.onboard.window docking-shrink-workarea false || true
    gsettings set org.onboard.window force-to-top true || true
    gsettings set org.onboard start-minimized true || true
    gsettings set org.onboard show-status-icon false || true
    pgrep -u "$(id -u)" -f /usr/bin/onboard >/dev/null || onboard &
fi

# "Keluar ke desktop" in Admin: the app, maybe in a container, leaves a file and
# this closes the browser. Removing the file tells the app it was heard. `exec`
# below keeps the process id, so $$ is the browser.
rm -f "$EXIT_REQUEST" # from before this start: must not close the new browser
(
    while sleep 1 && kill -0 "$$" 2>/dev/null; do
        if [ -e "$EXIT_REQUEST" ] && rm -f "$EXIT_REQUEST"; then
            sleep 1 # let the answer that signs the admin out arrive
            kill "$$"
        fi
    done
) &

for browser in chromium-browser chromium; do
    if command -v "$browser" >/dev/null; then
        # The station polls on timers; never let Chromium throttle or park the
        # page as "hidden/occluded"; GPU compositing on the Jetson can leave the
        # screen stale until the mouse moves. password-store=basic: no keyring
        # unlock prompt after auto-login (it pulls the station out of full screen).
        exec "$browser" --kiosk --incognito --noerrdialogs --no-first-run \
            --disable-background-timer-throttling \
            --disable-renderer-backgrounding \
            --disable-backgrounding-occluded-windows \
            --disable-gpu-compositing --disable-renderer-accessibility \
            --password-store=basic \
            --disable-session-crashed-bubble --disable-infobars \
            --disable-translate --check-for-update-interval=31536000 "$URL"
    fi
done
if command -v firefox >/dev/null; then
    exec firefox --kiosk "$URL"
fi
echo "station.sh: no chromium-browser, chromium or firefox found" >&2
exit 1
