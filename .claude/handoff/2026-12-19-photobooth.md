# Handoff 2026-12-19: Photobooth (branch `added-photobooth`)

Technical reference: `docs/PHOTOBOOTH.md` (flow, files, routes, config, camera size switch, storage). Read that first; this file is state and next steps only.

## Goal and user decisions
- New admin menu **Lainnya ▸ Photobooth** for event visitors (e.g. Capstone Design): anyone, **no login**, at the **station screen** with the **station USB camera**.
- Delivery: **QR download** (no email/WhatsApp, no personal data). Link valid 7 days.
- Admin host is behind Cloudflare Access (email OTP), so visitors cannot open links there. User first tried an Access bypass on `/pb`, which did not work (requests to `/pb` still went to the admin Access app, same `aud`). User then chose a **separate subdomain `foto.labfabrikasi-itb.my.id`** without Access; the app serves only `/pb/*` on that host.
- **Each shot starts with a press** (Mulai foto, then Ambil foto N), then the 3-2-1 countdown.
- Also keep the **plain shots** (no template), **not mirrored**, at the **highest resolution the camera gives**.
- Overlays: 36 PNGs in `static/photobooth/overlays/` (4 themes × 2/3/4 photos × band top/middle/bottom), made by the user.

## Branch and working-tree state
- Branch `added-photobooth`, pushed to `origin` (remote is SSH: `git@github.com:Naktekfis/tpt-rfid.git`; HTTPS had no credentials on the dev laptop). Not merged to `main`, no tag, **not deployed**.
- Commits on top of `main` (`32bc1e0`): overlay PNGs; feature; Access-bypass download page; foto subdomain + host lock; press-per-shot + plain shots; camera size switch + unmirrored plain + docs + this handoff.
- The first commit (overlays) has a `Co-Authored-By: Claude` trailer; AGENTS.md says no AI trailers. The later commits have none. Rewriting history needs the user's OK (gate), so it was left as is.
- Local `.venv` (Python 3.12, gitignored) was created on the dev laptop for tests; the target is still Python 3.8 (code is py38-safe, ruff passes; not run on 3.8).

## Verified
- `ruff check .`: clean. `.venv/bin/python -m pytest -q`: **769 passed, 2 skipped** (70 in `tests/test_photobooth.py`).
- `node --check` on both new JS files. `node --test tests/js/`: 15 pass, 5 fail. The same 5 fail on `main` without this work (`UI.rowMenu is not a function` in `hmi_polling.test.js` and others); pre-existing.
- Threaded smoke run of the press flow (real threads, fake camera): waits after each shot until `shoot()`, finishes with N plain files.
- Sample strips rendered from synthetic frames and checked by eye (stack and 2×2 grid).

## Not verified (do these first on hardware)
1. **Camera size switch on the real station camera** (`OpenCVCamera.request_size` → MJPG + width/height via V4L2 while streaming). Only tested with a fake capture device. Check the log line `Camera 0 size WxH (asked 3840x2160)`, the size of a plain shot, and that `/camera/stream`, security clips and obstruction detection keep working after a few shots. If the driver misbehaves, set `PHOTOBOOTH_STILL_WIDTH=0` (no switch, 640×480) or set the camera's exact max size.
2. **Booth screen layout** on the station display (no browser was available; templates only checked via test client). Landscape: stage left, panel right; portrait: stacked.
3. MJPEG preview drawn into canvases from an offscreen `<img>` (`.booth__stream`): should work in Chromium; confirm the slots show live video.
4. Visitor download on a real Android and iPhone over mobile data.

## Remaining work, in order
1. **User (Cloudflare dashboard)**: tunnel `tpt-jetson` → Public Hostname → add `foto.labfabrikasi-itb.my.id` → `http://localhost:5000`, **no Access application**. Remove the unused `/pb` bypass Access app if one was created.
2. **Deploy** (gate: needs the user's OK): merge `added-photobooth` into `main`, `git tag -a vYYYY.MM.DD[.N]`, push main + tag, `scripts/deploy_jetson.sh <tag>`. No new requirements (OpenCV is already on the Jetson). New folder `instance/photobooth/` is created on first save.
3. After deploy, from any machine: `curl -sI https://foto.labfabrikasi-itb.my.id/pb/x` should **not** redirect to `*.cloudflareaccess.com` (expect the app's 404 text), and `https://foto.labfabrikasi-itb.my.id/admin` must be 404.
4. Hardware checks from "Not verified".
5. Optional, ask the user: rebuild the static UI demo (`scripts/build_demo.py`) if they want the photobooth in it; it was not touched.

## Open questions for the user
- Plain shots keep the full frame (4:3 or the camera's ratio), not cropped. Fine as is unless they ask.
- On 4-photo layouts the slots are portrait, so much of a 4:3 frame is cropped in the strip.

## Relevant paths
- `utils/photobooth.py`, `routes/photobooth_routes.py`, `utils/camera.py` (size switch, `STREAM_MAX_WIDTH`), `config.py` (`PHOTOBOOTH_*`), `app.py` (wiring after the analytics blueprint), `templates/{admin_photobooth,photobooth_booth,photobooth_download}.html`, `static/js/{admin_photobooth,photobooth_booth}.js`, `static/css/photobooth.css`, `tests/test_photobooth.py`, `deploy/jetson/README.md` (Cloudflare note), `docs/PHOTOBOOTH.md`.

## Next command
```bash
git switch added-photobooth && git pull && .venv/bin/python -m pytest -q tests/test_photobooth.py
```
