# Handoff 2026-12-18: implement the approved layouts (station, passkey, tanpa izin, Analitik PDF, UI polish, rename)

## Goal and status
- The layout round is finished and the user approved it on 2026-12-18 ("oke lanjut handoff"). No app code was changed in that round.
- This file splits the implementation into five sessions, A to E. Kick-off messages to paste are in `2026-12-18-implementation/KICKOFF.md`.
- **Canvas (source of truth for looks):** https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd (Design artifact, slug `34222d0e-7dcf-4f6b-bf7c-fe1b0c83a5fc`, version `1797555600-f642`). Its pages:
  - 1 Station (mahasiswa)
  - 2 Login Mode Admin
  - 3 Home & Alat
  - 4 Analitik & PDF
  - 5 Peminjam & daftar

  Pages named "Arsip · ..." are superseded; do not build from them.
- **Decisions:**
  - `.claude/handoff/2026-12-18-layout/BRIEF.md` (rounds 1-6; a later round overrides an earlier one).
  - Memory `station-no-return-decisions.md` items 1-13 says the same.
  - Treat these as decided. Do not reopen them.
- **Mockup sources (local, per group):** `.claude/handoff/2026-12-18-layout/<group>/`. Each has:
  - `gen.py`: the exact markup changes applied to real DOM.
  - `site/<Board>.html`: a local preview, open it in a browser.
  - `shots/*.png`: screenshots.
  - CSS to port:
    - `login/deltas/{kiosk,pages,ui}.css`
    - `station/deltas/station.css`
    - `alat/alat.css` and `alat/a4.css`
    - the phone title bar CSS inside `peminjam/gen.py` (the R2 block and `ptop()`).

  These CSS files are mockup overrides on top of the real `static/css`: fold them into the real files, do not copy them wholesale.

## Branch / tree state at handoff
- Branch `main` at `d2a440d` (Kiosk QR login). The working tree is clean apart from untracked handoff folders and `.playwright-mcp/`.
- The handoff folders (~19 MB with screenshots) are untracked. Commit only the `.md` files and `BRIEF.md` if the user wants them in git; leave `shots/`, `site/` and the bundles untracked.

## Decisions every session must respect
- The word "kiosk" disappears from the UI, and the code is renamed in session E. Until E runs, keep code names as they are and write only UI copy as "station".
- No em dash (—) in any UI copy. Browser title is just "Orbit". Orbit = "Open-rack RFID-based Borrowing and Inventory Tracking".
- **Returns:**
  - Returning needs no login. A tool read back on the rack closes the loan.
  - The 120 s / 30 s "back quickly" rule stays.
  - No return flow, no "Kembalikan" button, no "tap KTM within 30 s".
- **"Diambil tanpa izin" replaces alarms:**
  - "Alarm terbuka" and "Matikan alarm" are gone.
  - A unit taken without a session gets a passive "Diambil tanpa izin" marker (time + camera clip link) on Alat, Home and Keamanan.
  - The marker clears by itself when the unit is read on the rack again.
  - The station may beep and show a notice. Nothing needs acknowledging.
  - Reuse the `AlarmEvent` table; drop the ack/close routes.
- **Student login:**
  - KTM tap on the PN532 reader (the code still says RC522 in AGENTS.md; check `NFC_READER_MODEL` on the device), OR phone via passkey.
  - Phone flow: station "QR login" screen shows a QR that rotates every 30 s and is one-time → student scans with the normal camera → taps the link preview → `/p/<token>` page → OS passkey sheet (fingerprint, face, or the phone's own PIN/pattern) → station session starts. There is no button on the phone.
  - The old QR-by-email login (`utils/qr_login.py`, NIM keypad, station camera QR read) is removed.
- **Registration** (admin-only; station screen or admin phone):
  - Steps: NIM/data diri → Foto wajah → Kartu → Hubungkan HP. All four are mandatory; "Daftar" is enabled only when all are done.
  - No card registration from the PC desktop.
  - No KTM / non-KTM distinction anywhere: delete the `other` card exception paths. Copy may still say "bawa KTM".
  - "Hubungkan ulang HP" revokes the old passkey. "Lepas kartu" is allowed.
- **Wording:**
  - "Tautkan" → "Hubungkan".
  - "Pindai" → "Scan", with natural grammar: "Scan QR", "di-scan", "men-scan".
  - Admin menu "Ringkasan" → "Home".
  - Page 5 (registration) copy addresses the admin: "Minta mahasiswa men-scan QR ini".
- **Student station copy** uses the user's own casual tone, edited by the user on the canvas: "Tempelkan KTM di reader kartu", "Mau Balikin? Taro aja alatnya di rak. Ga perlu di-tap atau scan ya.", "Butuh bantuan? Minta tolong ke Pak Indra di WS, termasuk buat daftar juga." Copy from the canvas boards, not from older handoffs.
- **Station Mode Admin:** face login only, laid out like the desktop login. The PIN pad appears only after 3 failed face attempts; the PIN itself stays as it is (hardcoded/env). Removing the PIN is parked; see the memory note.
- **Phone admin UI:**
  - White, text-first title bar: left = "‹ Kembali"/"Batal"/empty, centre = title (+ subtitle), right = one teal text action.
  - The Orbit logo appears only on Home.
  - The primary action floats (sticky above the tab bar).
  - Dates are short ("17 Des").
  - Everything must survive 130% Android text scaling. There is no `textZoom` cap.
- **Look and motion:**
  - The Orbit logo is one size everywhere: 36 px high on station, PC and login; 24 px on phone.
  - Credit block everywhere: row 1 = "Developed with" + a hairline rule on the same line. Row 2 = ITB | TF logos + "Lab Fabrikasi / TF ITB", flush left.
  - Animations stay calm (200-400 ms, ease-out); all motion is off under `prefers-reduced-motion`.
- **Analitik and PDF:**
  - "Perlu perhatian" is no longer alarm-based. It lists: habis di rak, high usage, often late, never borrowed. "Alarm per unit" is removed.
  - One combined A4 PDF is generated server-side with **reportlab** (new dependency approved; pin a version that supports Python 3.8). There is no print dialog.
- **Defaults the user accepted:**
  - The QR login screen returns home after 60 s idle.
  - The 2-minute admin card-read timer stays.
  - Put a sticker marking the PN532 position on the real station.
  - Test QR distance and passkey on a real Android and a real iPhone.

## Sessions (run in this order; A and C may run in parallel in separate worktrees)

### A. Station flow, "tanpa izin" marker, station QR + passkey login
- **Canvas page 1** (boards R2St*, R2HP*) and the "Diambil tanpa izin" parts of page 3.
- **Station session:**
  - Borrow only; remove return states and paths in `utils/kiosk.py`, `static/js/kiosk.js` and `templates/kiosk.html`.
  - "Anda pinjam" is a fixed-height scroll box, so the rack stays visible.
- **Home (standby):**
  - Photo, then the 1-2-3 steps, then rack status.
  - A "Pembaca kartu ›" tab at the right edge, mid-height (the physical PN532 sits beside the screen, middle-right).
  - "Bingung? Ketuk di sini" stays stronger than the "QR login" button.
- **Bantuan:** gets the PN532 illustration plus a small screen map.
- **Presence:**
  - Replace alarm raise/ack with the marker in `utils/presence*.py` and `utils/tool_presence.py`.
  - The marker is set on `AlarmEvent` (no ack) and cleared on the rack read.
  - Keep the camera clip link.
- **Passkey (WebAuthn):**
  - RP id `admin.labfabrikasi-itb.my.id`. Pick a pure-Python WebAuthn library that installs on Python 3.8 (check with Context7 / PyPI for the pinned version).
  - New table for phone passkeys: credential id, public key, sign count, student id, created, revoked.
  - Routes:
    - `GET /api/station/qr`: rotating 30 s one-time token.
    - `GET /p/<token>`: page with no admin session. It runs the assertion and consumes the token only after a valid assertion; link-preview bots must not consume it.
    - Registration ceremony at `/t/<token>`, plus `POST /api/admin/phone-link/start`, a status poll, and revoke.
  - New station states `qr_expired` and `phone_unlinked`.
- **External setup:** Cloudflare tunnel ingress may need `/p/*` and `/t/*`. This is outward-facing: confirm with the user first.
- **Delete** `utils/qr_login.py`, its routes, template parts, tests and email, and the station NIM keypad.
- **Gates:** auth change, hardware, deploy. Rehearse the passkey on a real Android and a real iPhone before calling it done.

### B. Peminjam / registration: 4 mandatory steps, Hubungkan HP, card handling
- **Canvas page 5** (R2StDaftar*, R2StTautkanHP*, R2StPeminjam, R2StKelola, R2HP*).
- **Depends on A's passkey table and routes**: start after A is merged, or agree the table shape first.
- **Registration:**
  - NIM → foto → kartu → Hubungkan HP, all required. This applies to students and to non-students (Dosen/Tendik/Lain-lain).
  - Remove: the `other` card exception paths (`nfc_card_exceptions` use, the `register.js` choice, the `utils/borrowers.py` other-card path) and PC card registration.
- **Peminjam list and Kelola:**
  - The Peminjam API returns `phone_linked`.
  - Kelola offers "Hubungkan ulang HP" (revoke + new link) and "Lepas kartu" (new route).
- **Phone card flow:** R2HPKartu* boards (start, ready, reading with the calm motion, success, card already used, NFC off, timeout, release).
- **DB wipe of the current dummy students:**
  - The user said the data is dummy and may be wiped instead of migrated.
  - It is destructive on the Jetson, so ask for explicit confirmation at that moment.
  - Back up first (`deploy/jetson/update.sh` already backs up to `~/tpt-deploys/`).

### C. Analitik + reportlab PDF
- **Canvas page 4** (St/PC/HPAnalitik*V2, A4Laporan1-3); Analitik was already approved in round 4.
- **`utils/analytics.py`:**
  - New fields: `empty_seconds`, late per type, never-borrowed units, peak hour, notes `{tag,name,text}`.
  - "Perlu perhatian" is no longer alarm-based. "Alarm per unit" is removed.
- **Copy:**
  - Remove the "angkatan dibaca dari NIM" note and the "hanya terhadap mode admin" phrase.
  - Add a quiet "Keterangan" footnote between the pemakaian table and "Waktu ramai".
- **PDF:**
  - One combined A4 PDF from reportlab, returned as a download.
  - Remove `window.print()` (`static/js/admin_analytics.js:385`) and the print CSS (`static/css/pages.css` ~1484).
  - Add reportlab to `requirements.txt`, pinned for Python 3.8, and to the Jetson install.

### D. UI polish (admin + login + phone)
- **Canvas pages 2 and 3**, plus the phone header on every page.
- **Login:** station Mode Admin is face-only; PIN after 3 failed face attempts. Polish the phone login (HPLogin).
- **Phone:**
  - Title bar spec as above.
  - Sticky primary actions.
  - Short dates.
  - 130% text scaling.
  - Fix the Alat list bug: the `.table td[data-label=Status]` absolute position in `pages.css` overrides the phone rule and cuts the text.
- **Every layout:** Orbit logo one size, the new credit block, calmer animations.
- **Renames:** "Ringkasan" → "Home" in menus and tab bar; "Pindai" → "Scan".
- **Keamanan:** clips tied to "Diambil tanpa izin" events, plus storage usage, no ack. Coordinate with A if A has not landed yet.
- **Verify** with Playwright at 1360x768, 1440, 390 and 360, and at 130% text.

### E. Rename kiosk → station, em dash sweep, titles (last, after A-D are merged)
- About 560 occurrences: files, classes, routes, `/api`, env, templates, JS, tests, `deploy/jetson/kiosk.sh` + `.desktop` autostart, `desktop/src/policy.cjs` (+ its `npm test`), AGENTS.md/CONTEXT.md.
- Keep for one release:
  - a `/kiosk` → `/station` redirect;
  - a `KIOSK_*` → `STATION_*` env fallback.
- Do not rename `legacy/face/`.
- Remove all em dashes from copy (~50). Browser title "Orbit".
- **Gates:** Jetson autostart/deploy change. Deploy via tag + `scripts/deploy_jetson.sh`, never rsync.

### Afterwards: docs
Use `docs-knowledge` on Sonnet. Update AGENTS.md (station, passkey, no QR-by-email, reportlab, PN532) and CONTEXT.md. Mark older handoffs superseded:
- 2026-12-17-qr-login
- 2026-12-18-qr-login
- the QR parts of 2026-12-18-guide

## Open items / risks
- **Passkey on iPhone and Android in the real setup:** Cloudflare tunnel, RP id, and link-preview tap behaviour. Test early in A.
- **R2HPBelumTertaut** is tall (880 px board); check it on a small iPhone.
- **Real station:**
  - The "Pembaca kartu ›" tab assumes the PN532 is mounted at screen mid-height; move the tab if it is not.
  - Confirm whether the reader is a PN532 or an RC522 (AGENTS.md says RC522 on SPI).
- **Wiping the DB on the Jetson:** ask first.

## Next command
Paste kick-off A (and C, if running in parallel) from `2026-12-18-implementation/KICKOFF.md` into a new session.
