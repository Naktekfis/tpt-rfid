# Admin Lab desktop (Windows x64, Ubuntu x64)

A window on `https://admin.labfabrikasi-itb.my.id/admin`, nothing more. All pages, login,
data and business logic stay on the Jetson; web updates need **no** rebuild. Rebuild only for
an Electron security update or a change to the shell's rules (domain, Access team host,
allowed pages/devices).

## Install
- **Windows**: run `admin_lab-<ver> Setup.exe` (unsigned: SmartScreen asks once, "More info → Run anyway"). Start menu: *Admin Lab Fabrikasi TF ITB*.
- **Ubuntu 22.04+**: `sudo apt install ./admin-lab_<ver>_amd64.deb`, then open *Admin Lab* from the app menu.
- Uninstall: Windows "Apps & features"; Ubuntu `sudo apt remove admin-lab`.

## Use
1. Open the app: the Cloudflare Access page asks for your email, then the OTP code from your email.
2. Then the normal admin login (PIN or face). The dashboard opens.
3. Closing the window is not logout. Menu *Aplikasi → Keluar semua sesi / Ganti akun* logs out of admin and Access and clears this app's login data (downloads stay).

Login data lives in the OS user's profile (`%APPDATA%\Admin Lab Fabrikasi TF ITB`, `~/.config/Admin Lab Fabrikasi TF ITB`), never shared with Chrome or other users.

## What the shell allows (`src/policy.cjs`, tested in `tests/`)
- Pages: `/admin` and `/admin/...` on the admin origin, `/cdn-cgi/access/...`, and the exact Access team `https://icy-meadow-7670.cloudflareaccess.com`. Everything else (station, `/`, other sites, `file:`, popups, webviews) is blocked; a blocked same-site page goes back to `/admin`.
- Camera (video only, asks once per run): `/admin/login`, `/admin/register`, `/admin/security`.
- USB reader (Web Serial): `/admin/input_tool` only, through a port chooser every run; grants are not stored on disk.
- Downloads: blobs made by an admin page and `/api/admin/...` files, always via the Save dialog.
- Renderer: sandboxed, no Node, no preload, no IPC. Packaged builds have DevTools off and Electron fuses set (no RunAsNode, asar-only, cookie encryption).

## USB reader (VX6336, CH340 1a86:7523)
- Windows: CH340 driver usually installs itself; otherwise IT installs the signed WCH driver.
- Ubuntu: `sudo usermod -aG dialout $USER`, log out/in. If the port vanishes on plug, `brltty` may grab CH340: `sudo apt remove brltty` (your call).

## Build
```bash
cd desktop
npm ci && npm test
npm start                                   # dev; TPT_DESKTOP_ORIGIN=http://localhost:5000 npm start for a local server (own profile)
npm run make -- --targets @electron-forge/maker-deb,@electron-forge/maker-zip   # Linux
```
Windows Setup.exe is built by `.github/workflows/desktop-build.yml` on a `desktop-vX.Y.Z` tag (draft release, unsigned). Bump `version` in `package.json` first.

## Not done / known limits
- Builds are unsigned (no certificate). No auto-update: install the new version over the old one.
- Real OTP login, PIN/face login, camera, USB reader, and exports inside the app were not tested end-to-end yet (only the redirect to the Access login was).
- If the Access team host changes, the app is blocked at login until rebuilt.
