# Mini PC (amd64, Debian 13): one Docker container

Layout on the host, `/home/server/tpt-rfid/`:

    compose.yaml   (copy of the repo's)
    .env           (secrets; see .env.example)
    instance/  uploads/  models/   (models/ is mounted read-only)

`.env` needs a private `SECRET_KEY`, or the app refuses to start (`compose.yaml` sets
`FLASK_ENV=production`). Generate one with `python3 -c 'import secrets; print(secrets.token_hex(32))'`.
Changing the key signs everyone out.

`.env` also needs `ADMIN_PIN_HASH`, or the app refuses to start. Set it from the image:

    docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD:/work" \
        ghcr.io/naktekfis/tpt-rfid:<tag> python scripts/set_admin_pin.py /work/.env

The PIN is exactly 6 digits (the station keypad sends it after the sixth). A longer
PIN set earlier cannot be typed on the station: set a new one.

Run:

    cd /home/server/tpt-rfid
    GID_DIALOUT=$(getent group dialout | cut -d: -f3) \
    GID_VIDEO=$(getent group video | cut -d: -f3) \
    TAG=<tag> docker compose up -d

Compose also reads `.env` for `${...}` values, so `TAG`, `GID_DIALOUT`, `GID_VIDEO` may go there too (defaults: `local`, 20, 44; Debian's dialout/video are 20/44).
The container runs as uid 1000, so `instance/` and `uploads/` must be owned by 1000.

- `network_mode: host` is required: the app trusts loopback (127.0.0.1) as the station
  (`utils/helpers.py`); in a bridge network the station would look like a remote client.
  Gunicorn binds 127.0.0.1:5000.
- Readers are off by default (mock). In `.env` set `NFC_READER_ENABLED=true`,
  `NFC_READER_MODEL=pn532_uart`, `NFC_READER_PORT=/dev/ttyUSB0`, `RFID_READER_ENABLED=true`
  and `CAMERA_ENABLED=true` as each device is plugged in.
- `read_only: true`: the app writes only to `instance/`, `uploads/` and the `/tmp` tmpfs.
- Releases: push a tag `vYYYY.MM.DD[.N]` on main; `.github/workflows/docker-image.yml`
  runs the tests in the image and pushes `ghcr.io/naktekfis/tpt-rfid:<tag>`. Then
  `scripts/deploy_minipc.sh <tag>` (ssh alias `minipc`): pulls, backs up the DB, swaps
  `compose.yaml` and `TAG`/`IMAGE` in `.env`, restarts, waits for healthy, rolls back
  to the previous tag otherwise. Logs in `~/tpt-deploys/` on the mini PC.
- The GHCR package must be public (GitHub > Packages > tpt-rfid > settings) or the
  mini PC needs `docker login ghcr.io` with a read:packages token.
- Without a registry: `docker save tpt-rfid:local | ssh minipc docker load`.

Keluar ke desktop (Admin > Lainnya, station screen only): the container cannot reach
the browser on the host, so the app writes `instance/exit-desktop.request` and
`station.sh` on the host removes it and closes the browser it started. For this:

- `station.sh` is a copy outside the image and `deploy_minipc.sh` does not update it: copy
  `deploy/jetson/station.sh` over it whenever it changes, then log out and in (or reboot).
- It must know the mounted folder. In `~/.config/autostart/tpt-rfid-station.desktop`:
  `Exec=env TPT_RFID_INSTANCE=/home/server/tpt-rfid/instance <path to>/station.sh`
- The desktop user must be able to delete files in `instance/` (owned by uid 1000).

If Admin says "Station tidak bisa ditutup dari sini", nothing took the request within
4 s: one of these is missing.

Host setup done on 2026-12-20 (outside Docker): Docker CE + compose plugin, log
rotation in /etc/docker/daemon.json, GDM autologin for `server` with Wayland off
(station.sh uses xset), sleep targets masked, chromium/unclutter/onboard,
`station.sh` + `~/.config/autostart/tpt-rfid-station.desktop`, cloudflared
(installed, no tunnel yet), sshd key-only, and `tpt-rfid-backup.timer` (03:00,
`docker compose exec -T app python deploy/jetson/backup_db.py` into
`instance/backups/`). The Windows dual-boot partition and RTC mode are untouched.
