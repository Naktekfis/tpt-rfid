# Kick-off messages (paste one into a new Claude Code session in /home/ahmad/tpt-rfid)

Order: A (with C in parallel if you like) → B → D → E → docs.

---

## A. Station flow + "Diambil tanpa izin" + QR login with a passkey

Read `.claude/handoff/2026-12-18-implementation.md`, then do session A: "Decisions every session must respect" and "A." in that file. Treat those decisions as fixed.

Look and copy come from canvas page 1 "1 Station (mahasiswa)": https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd. Read the boards with read_file. The local previews are in `.claude/handoff/2026-12-18-layout/station/site/`, the CSS in `station/deltas/station.css`, and the markup changes in `station/gen.py`.

Work on a branch, e.g. `station-passkey`.

1. Plan first with explore-plan: which WebAuthn library (Python 3.8), the table, the routes, and the station states.
2. Show me the plan before you touch auth.
3. Implement.
4. Run `scripts/check.sh`.
5. Test the passkey flow on my real Android and iPhone through the tunnel before deploying.

Changes to the Cloudflare tunnel and deploys need my OK.

---

## B. Peminjam / registration: 4 mandatory steps + Hubungkan HP

Read `.claude/handoff/2026-12-18-implementation.md`, then do session B: "Decisions every session must respect" and "B." in that file. Session A (passkey + phone-link routes) must be merged first; check `git log`.

Look and copy come from canvas page 5 "5 Peminjam & daftar": https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd. Local material is in `.claude/handoff/2026-12-18-layout/peminjam/`.

Work on a branch, then:
- Remove the KTM/"Tidak punya KTM" paths and PC card registration.
- Add "Hubungkan ulang HP" and "Lepas kartu".
- Return `phone_linked` in the Peminjam API.

The dummy students on the Jetson may be wiped, but ask me right before you do it, after a backup. Finish with `scripts/check.sh`.

---

## C. Analitik + PDF with reportlab

Read `.claude/handoff/2026-12-18-implementation.md`, then do session C: "Decisions every session must respect" and "C." in that file.

Look and copy come from canvas page 4 "4 Analitik & PDF" (boards *AnalitikV2 and A4Laporan1-3): https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd. Local material is in `.claude/handoff/2026-12-18-layout/alat/` (`a4.css`, `alat.css`, `gen.py`).

Work on a branch, then:
- Add the new fields in `utils/analytics.py`.
- Make "Perlu perhatian" no longer alarm-based.
- Generate one A4 PDF with reportlab, pinned for Python 3.8, as a direct download; remove `window.print()` and the print CSS.

Add a test that the PDF is generated (non-empty, `%PDF` header, 3 pages from sample data). Finish with `scripts/check.sh`.

---

## D. UI polish: login, phone header, credit, logo, Home/Scan

Read `.claude/handoff/2026-12-18-implementation.md`, then do session D: "Decisions every session must respect" and "D." in that file.

Look comes from canvas pages 2 "Login Mode Admin" and 3 "Home & Alat", plus the phone title bar on every page: https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd. Local material:
- `.claude/handoff/2026-12-18-layout/login/deltas/*.css`
- `alat/alat.css`
- the `ptop` CSS in `peminjam/gen.py`

Work on a branch, then:
- Station Mode Admin is face-only, with the PIN after 3 failures.
- White text-first phone header, sticky primary action, short dates, 130% text.
- Fix the Alat Status column on phone.
- Same Orbit logo and new credit block everywhere.
- "Ringkasan" → "Home", "Pindai" → "Scan".

Verify with Playwright at 1360x768, 1440, 390, 360 and at 130% text; show me screenshots. Rebuild the demo (`scripts/build_demo.py`). Finish with `scripts/check.sh`.

---

## E. Rename kiosk → station + em dash + title "Orbit" (last)

Read `.claude/handoff/2026-12-18-implementation.md`, then do session E. A-D must already be merged into main.

Rename "kiosk" to "station" everywhere: files, classes, routes, `/api`, env, templates, JS, tests, `deploy/jetson/kiosk.sh` + `.desktop`, `desktop/src/policy.cjs` + its tests, AGENTS.md/CONTEXT.md. Keep for one release:
- a `/kiosk` → `/station` redirect;
- a `KIOSK_*` env fallback.

Do not rename `legacy/face/`.

Also:
- Remove all em dashes in UI copy.
- Browser title "Orbit".

Do it mechanically with a script on a branch. Run `scripts/check.sh` and `cd desktop && npm test`. Deploying to the Jetson (autostart changes) needs my OK: tag + `scripts/deploy_jetson.sh`.

---

## Docs (after E)

Use docs-knowledge on Sonnet:
- Update AGENTS.md and CONTEXT.md for station, passkey login, no QR-by-email, reportlab PDF, the PN532 reader and "Diambil tanpa izin".
- Mark the old QR-login handoffs as superseded.
