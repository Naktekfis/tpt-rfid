# Mini PC (amd64, Debian 13): one Docker container

Layout on the host, `/home/server/tpt-rfid/`:

    compose.yaml   (copy of the repo's)
    .env           (secrets; see .env.example)
    instance/  uploads/  models/   (models/ is mounted read-only)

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

Host setup done on 2026-12-20 (outside Docker): Docker CE + compose plugin, log
rotation in /etc/docker/daemon.json, GDM autologin for `server` with Wayland off
(station.sh uses xset), sleep targets masked, chromium/unclutter/onboard,
`station.sh` + `~/.config/autostart/tpt-rfid-station.desktop`, cloudflared
(installed, no tunnel yet), sshd key-only, and `tpt-rfid-backup.timer` (03:00,
`docker compose exec -T app python deploy/jetson/backup_db.py` into
`instance/backups/`). The Windows dual-boot partition and RTC mode are untouched.
