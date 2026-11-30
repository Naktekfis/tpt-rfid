#!/usr/bin/env bash
# Open the app full-screen once the local server answers.
# Started from ~/.config/autostart/tpt-rfid-kiosk.desktop at desktop login.
set -u

URL="${TPT_RFID_URL:-http://127.0.0.1:5000/kiosk}"

# Wait up to ~2 minutes for gunicorn (first boot on microSD is slow).
for _ in $(seq 1 120); do
    if curl -fs -o /dev/null "$URL"; then
        break
    fi
    sleep 1
done

# No screen blanking or power saving.
xset s off || true
xset -dpms || true
xset s noblank || true

# Hide the mouse cursor if unclutter is installed.
if command -v unclutter >/dev/null; then
    unclutter -idle 0.5 -root &
fi

# On-screen keyboard: Onboard docks at the bottom, stays above the kiosk and
# pops up on text focus (needs toolkit accessibility + Chromium's a11y flag).
if command -v onboard >/dev/null; then
    gsettings set org.gnome.desktop.interface toolkit-accessibility true || true
    gsettings set org.onboard.auto-show enabled true || true
    gsettings set org.onboard.window docking-enabled true || true
    gsettings set org.onboard.window force-to-top true || true
    gsettings set org.onboard start-minimized true || true
    gsettings set org.onboard show-status-icon false || true
    pgrep -u "$(id -u)" -f /usr/bin/onboard >/dev/null || onboard &
fi

for browser in chromium-browser chromium; do
    if command -v "$browser" >/dev/null; then
        # The kiosk polls on timers; never let Chromium throttle or park the
        # page as "hidden/occluded"; GPU compositing on the Jetson can leave the
        # screen stale until the mouse moves. password-store=basic: no keyring
        # unlock prompt after auto-login (it pulls the kiosk out of full screen).
        exec "$browser" --kiosk --incognito --noerrdialogs --no-first-run \
            --disable-background-timer-throttling \
            --disable-renderer-backgrounding \
            --disable-backgrounding-occluded-windows \
            --disable-gpu-compositing --force-renderer-accessibility \
            --password-store=basic \
            --disable-session-crashed-bubble --disable-infobars \
            --disable-translate --check-for-update-interval=31536000 "$URL"
    fi
done
if command -v firefox >/dev/null; then
    exec firefox --kiosk "$URL"
fi
echo "kiosk.sh: no chromium-browser, chromium or firefox found" >&2
exit 1
