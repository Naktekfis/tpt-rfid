# Shared brief: 2026-12-18 layout round (mockups only, no app code)

Canvas: Design artifact "Analitik", slug `34222d0e-7dcf-4f6b-bf7c-fe1b0c83a5fc` (https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd).
**Agents do NOT publish to the canvas** (the lead merges and publishes once). Agents may `upload_asset` for new CSS bundles/images and use the returned `/_blob/...` paths.

## Pipeline (copy it, don't reinvent)
- Reference implementation: `.claude/handoff/2026-12-17-qr-login/gen.py` + `shot.sh` (and `2026-12-17-registration/gen.py`, `2026-12-17-analytics/gen.py` + `an.css`). gen.py takes real DOM dumped from the running dev app (or `scripts/build_demo.py` pages via headless Chrome), edits it, inlines/links the real CSS bundle from `static/css`, writes `site/<Board>.html` (local preview with local fonts) and `root/project/<Board>.dc.html` (canvas artboard, CSS bundle via blob link, fonts via existing blobs listed in gen.py `FONTS`).
- Read the type's instructions once if needed: `read_file` slug above, path `SKILL.md` (dc.html format), or copy the structure of an existing board (`read_file project/KioskQPHome.dc.html`).
- Board names: prefix `St` (station 1360x768), `PC` (1440), `HP` (390x844, taller if it scrolls), `A4` (794x1123). Sizes: station 1360x768, PC 1440 wide, phone 390.
- Screenshot EVERY board with headless google-chrome or Playwright at its size before reporting; fix clipping/overflow. Also check phone at 360 wide.
- Mock props for real app pages: dev app `.venv/bin/python app.py` (port 5000, mocks; admin PIN 133133 works; localhost = station screen, send `X-Forwarded-For: 10.0.0.9` header to get the phone/PC look). Stop servers you start. Several agents run in parallel: never use port 5000 (the bugfix agent's); run your own on your group's port with `.venv/bin/flask --app app run -p <port>` (login=5101, alat=5102, nfc=5103). The DB is shared (`instance/`): read only, create no data.

## Rules that apply to every board (user decisions, do not reopen)
- Word "kiosk" never appears: it is **station** ("Station", "di station"). No em dash (—) anywhere; use "-" or rephrase. Browser title is just "Orbit".
- Theme: Poppins; teal #0A464E, gold #EEB23A, cream #F2EAD3 via `static/css/tokens.css`; red only for warnings. Square corners, hairlines (design D). No ITB blue.
- Naming: mode = "Admin" ("Mode Admin"); the person = "Tendik"/"Pak Indra" in student copy. Header: logo+brand left, text menus with chevron (Alat ▾, Peminjam ▾, Lainnya ▾) centred, one red "Keluar" boxed right; "‹ Kembali" plain text above the title (not on Ringkasan/phone). Phone: bottom tab bar (Ringkasan, Alat, Peminjam, Lainnya), title bar with logo left + centred title, no footer on admin pages.
- **Orbit logo: one size everywhere** — station + PC + login = height 36px (121x36), phone = height 24px (81x24), same left inset as the content below it on every page (login included).
- **Credit block, new structure, everywhere it appears** (station home, login, admin page bottom): row 1 = "Developed with" label followed on the same line by a hairline rule filling the rest of the width. Row 2 (below) = ITB logo | thin vertical line | TF logo, then "Lab Fabrikasi" / "TF ITB" on two lines; the whole row flush LEFT. Same order and look on every page; must not wrap at 360 wide; on phone admin pages it must not sit under the tab bar (add bottom padding).
- Return needs no login: students authenticate only to borrow (and register). Returning = put the tool back on the rack. No "Kembalikan" button/flow, no return state.
- No "alarm terbuka" / "Matikan alarm". A tool taken from the rack without a session = unit marker **"Diambil tanpa izin"** (since <time>, camera clip link), clears by itself when the tool is read on the rack again. Station may beep + show a notice; nothing to close/ack.
- User style: priority things easy to reach; calm but not boring; native-feeling phone (chips, 2x2 KPIs, cream-rule sections, two-line rows, bottom sheets).

## Deliverable per agent (in your own folder `.claude/handoff/2026-12-18-layout/<group>/`)
- `gen.py`, `site/`, `shots/*.png`, `root/project/*.dc.html`.
- `boards.json`: `{"page": {"id": "...", "name": "..."}, "boards": {"<Board>.dc.html": {"x":..,"y":..,"w":..,"h":..,"title":".."}}, "notes": {"<id>": {"x":..,"y":..,"w":420,"fill":"teal|orange|green","text":".."}}}` — titles and notes in Indonesian, no em dash; rows: station row y=0, PC row below, HP row below that (80px gaps like the existing pages); a teal note explaining the flow, an orange note for anything still open.
- Report (~25 lines): boards made, design choices, open questions, anything that needs a backend change.

## Round 2 decisions (later 2026-12-18) — these override anything above or on older canvas pages
- **Student login = linked phone.** At registration (station or admin phone) the step **"Tautkan HP" is mandatory**: the admin screen shows a QR (dynamic is fine), the student scans it with the normal phone camera and taps the link preview once; the phone page shows "HP tertaut ke <NIM/nama>" (no buttons, can be closed); the admin screen updates live to "HP tertaut ✓". No email in this flow.
- **Borrow:** the station home shows a QR that changes every ~20 s (one-time). Student scans + one tap on the preview -> phone shows "Sesi dimulai, lanjut di station" (no "Mulai pinjam" button) -> station enters the borrow session ("Sesi HP"). KTM tap still starts a session too ("Sesi KTM").
- Removed: QR login by email, NIM keypad on the station, station camera reading a QR, Microsoft Verified ID.
- **No KTM / non-KTM distinction** in the system: card step is optional ("Tempelkan KTM (opsional)"), no "Tidak punya KTM" choice, no KTM chip check copy. Student-facing copy may still say "bawa KTM atau HP yang sudah tertaut". "Lepas kartu" allowed; Kelola also has "Tautkan ulang HP".
- Defaults adopted: admin PIN exactly 6 digits (6 cells); station Mode Admin shows face + PIN together; unit detail opens by tapping the tool name; Ringkasan 3 stats; one row per unit taken without permission; "habis di rak" hidden ("-") for 1-unit tools.
- Station home also folds in the "Cara pakai" page (boards StGuideHome, StGuide, StGuideSesi, notes cp2-cp4 on page `cara-pakai`): help entry "Bingung? Ketuk di sini", no 1-2-3 strip, "Pinjaman berlaku 24 jam" box in the session.
- Existing board file names on the canvas must not be reused; prefix new boards with `R2` (e.g. `R2StHome.dc.html`).

## Round 3 (2026-12-18): passkey instead of cookie
- Tautkan HP creates a **passkey** for Orbit (RP `admin.labfabrikasi-itb.my.id`); each borrow = scan station QR -> tap preview -> system sheet "Gunakan passkey" -> fingerprint / face / the phone's own PIN or pattern -> "Sesi dimulai". Nothing biometric reaches Orbit. A phone without a screen lock must set one first. Passkey syncs via Google/iCloud, so a new phone or cleared browser keeps working; Tautkan ulang revokes the old passkey.

## Round 4 (2026-12-18) user feedback, overrides earlier rounds
- Copy: "Tautkan" -> **"Hubungkan"** everywhere (Hubungkan HP, Hubungkan ulang HP, "HP terhubung"). "Lepas HP" stays.
- Registration steps NIM (or data diri) -> Foto wajah -> Kartu -> Hubungkan HP: **all mandatory**, no "opsional" anywhere; Daftar enabled only when all four are done. No card registration from the PC desktop (drop that board).
- **Phone title bar (all admin phone screens), text-first:** left slot = "‹ Kembali" on pushed screens or "Batal" in forms/flows; the Orbit logo (24px) appears ONLY on Ringkasan (main menu); other tab roots have an empty left slot. Centre = title (optionally a small subtitle under it), centred as a block vertically, no baseline alignment tricks with the logo. Right = one text action in teal semibold (e.g. "Daftar"), no "+" glyph, vertically centred. All three slots on one 48-56px bar.
- **Phone primary actions float**: the main action of a page sits in a sticky bar above the tab bar / at the bottom of the viewport, so nobody has to scroll to the end. The credit block stays at the end of the content.
- Phone lists: never let a status chip cut text; shorten dates instead ("17 Des", no "Batas" label).
- **Animations:** review every motion; the card-reading spinner looks bad (replace with a calm, purposeful motion, e.g. a progress ring or the card settling onto the phone, ease-out, 200-400ms steps); all motion off under prefers-reduced-motion.
- Station Mode Admin: face login only, laid out like the desktop login ("Mode Admin", one button "Masuk dengan wajah"); the PIN pad appears only after 3 failed face attempts (existing StLoginPIN look).

## Round 5 (2026-12-18), last round before handoff
- Phone primary actions float (confirmed). White text-first phone header kept. Pages under Lainnya: empty left slot.
- The station NFC card reader is a **PN532** board (draw it as a clean vector, theme colours, no vendor logos).
- **Station home:** left panel = only borrowing with KTM ("Pinjam alat · Tempelkan KTM di pembaca") with a PN532 illustration showing where/how to tap (subtle motion ok, off under reduced motion). The QR is no longer on home: a secondary button bottom-right with a QR icon, label "QR login"; "Bingung? Ketuk di sini" must stay visually stronger than it. Small help line about Pak Indra where it reads naturally (e.g. "Butuh bantuan? Temui Pak Indra di lab.").
- **New QR login screen (station):** left panel = numbered steps (buka kamera HP, pindai, ketuk link, buka dengan sidik jari/wajah/PIN HP), right panel = large QR, rotating every **30 s** (quiet indicator), "Kembali" to home; auto back to home after inactivity.
- **Hubungkan HP at registration:** no visible countdown (the QR may rotate silently).
- **Page 5 is admin-only:** every copy line addresses the admin (Pak Indra/Tendik) operating the screen, e.g. "Minta mahasiswa memindai QR ini dengan kamera HP-nya", "Mahasiswa belum menghubungkan HP", not "Pindai QR ini" / "HP kamu". Student-facing pages are only the R2HP* student phone pages.
- **Text scaling:** phone boards must survive ~130% text size (Android font scaling): no fixed heights for text, wrap gracefully, check one screenshot per board with `html{font-size:130%}` or equivalent zoom of text only.

## Round 6 (2026-12-18), final touch-ups
- Admin menu item **"Ringkasan" -> "Home"** everywhere (header menus, phone tab bar, page titles, board copy).
- **"Pindai" -> "Scan"** in all copy, with natural Indonesian grammar ("Scan QR ini", "Minta Dimas men-scan QR ini", "QR sudah di-scan", "Scan dengan kamera HP").
- Station home is the standby landing page: photo + simple 1-2-3 copy (keep the round-5 wording) + tool status; no card/reader illustration on home. The **physical PN532 reader sits beside the screen at middle-right** (vertically centred, right side): home gets only a subtle cue pointing there (e.g. a small "Pembaca kartu ›" tab at the right edge, mid-height), and the PN532 illustration moves into the Bantuan (Cara pakai) screen, which otherwise stays as is.
- Session screen: the "Anda pinjam" list is a fixed-height container that scrolls, so the rack ("di rak sekarang") always stays visible; show a case with many borrowed tools.
