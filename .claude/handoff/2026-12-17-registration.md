# Handoff 2026-12-17: new registration layout + Daftar non-mahasiswa

## Goal and user decisions
- Implement both mockups in the app:
  1. **Daftar mahasiswa** (`/admin/register`): the existing form gets the new layout.
  2. **Daftar non-mahasiswa** (new): registration for people who are not students (Dosen / Tendik / Lain-lain). It uses an NFC card only, with no NIM and no Daftar NIM lookup.
- Mockups, approved by the user ("oke implementasiin dua-duanya"), on the Analitik canvas (slug `34222d0e-7dcf-4f6b-bf7c-fe1b0c83a5fc`):
  - Daftar mahasiswa page: https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd#page-daftar-mhs
  - Daftar non-mahasiswa page: https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd#page-dcb81aee8d83
  - Screenshots are in `.claude/handoff/2026-12-17-registration/*.png`.
- Rules decided by the user for non-students:
  - The loan limit stays **1 day**, the same as for students.
  - A **face photo is required** on the kiosk and on the phone. The existing rule stands: on a PC without a camera it is optional.
  - **Email is required**, because loan reminders use it.
  - Minimal copy: the explanation text about NFC cards was removed on purpose. Don't add helper text back.
- **NOT decided yet, ask before touching nav:** the proposal renames the menu group "Mahasiswa" to **"Peminjam"** (kiosk/PC header and phone tab). The group would hold Peminjam (one page, tabs Mahasiswa | Non-mahasiswa), Daftar mahasiswa and Daftar non-mahasiswa. The smaller alternative keeps "Mahasiswa" and adds the item "Daftar non-mahasiswa". The canvas shows the Peminjam version.

## Layout spec (both forms)
- **Kiosk/PC:**
  - Page head is only "‹ Kembali" plus the h1, with no lead paragraph.
  - Below it come three equal step columns (`grid repeat(3, 1fr)`, 64px column gap, a hairline divider in the middle of the gap, 1px ink rule on top). The columns are 1 / 2 Foto wajah / 3 Kartu NFC.
  - Step 2 and step 3 each hold a 190px-high frame: dark with a person icon showing "Belum ada foto", and cream with a card+waves icon showing "Belum ada kartu". Under each frame is one instruction line and one secondary button.
  - At the bottom a full-width footer bar holds "Belum lengkap: …" on the left and "Batal" plus a big primary "Daftar" on the right.
  - It must fit 1360×768 without scrolling. The mockup is 761 px for mahasiswa and 763 px to the Daftar button for non-mahasiswa.
- **Step 1, mahasiswa:**
  - The NIM input has a visually hidden label, because the step title is already "NIM".
  - Hint: "8 digit, diawali 133."
  - The existing `.nim-match` box shows the name and email.
  - One line under it: "Nama dan email diambil dari Daftar NIM."
  - Keep the kiosk NIM pad that opens on tap.
- **Step 1, non-mahasiswa ("Data diri"):**
  - Kategori is a segmented radio group: Dosen | Tendik | Lain-lain.
  - Nama lengkap, placeholder "Contoh: Dr. Budi Santoso".
  - Email, placeholder "nama@itb.ac.id".
  - "Unit atau instansi (opsional)", placeholder "Contoh: KK Instrumentasi dan Kontrol".
  - On the kiosk, text fields use `static/js/vkeyboard.js`.
- **Phone (pushed screen):**
  - Top bar: "Batal" on the left, aligned to the title baseline, and the page title in the centre.
  - Each step is an `m-sec` section with the 8px cream rule.
  - Photo and card rows: a 104×130 frame on the left, the instruction and a full-width button on the right. The card text on phone reads "…tempelkan kartu ke bagian belakang HP." Keep the Web NFC / Android bridge path (`nfc-adapter.js`).
  - A sticky bottom bar holds "Belum lengkap: …" and a full-width Daftar button.
- Step states are the existing `.is-done` (check mark) and `.is-next` (filled number) in `register.js` `updateSteps()`.
- **Peminjam list, tab Non-mahasiswa** (only if the nav proposal is accepted):
  - Table columns: Nama (+ category tag and unit), Email, Kartu, Pinjaman aktif, Kelola.
  - Filter values: Semua kategori / Dosen / Tendik / Lain-lain / Sedang meminjam / Kartu belum terdaftar.
  - Phone version: category chips (Semua, Dosen, Tendik, Lain-lain), search, then two-line rows.
- Mockup source:
  - `.claude/handoff/2026-12-17-registration/gen.py` holds the exact markup (`k_form`, `p_form`, `k_list`, `p_list`). Its `EXTRA` string is the CSS to port into `static/css/pages.css`; scope the phone part like the rest of phone-native (`html[data-variant]`).
  - `shot.sh` makes headless screenshots. Its paths point at the old scratchpad; adjust them before running.

## Current code (read 2026-12-17)
- Page `app.py:463` `admin_register()` → `templates/register.html` + `static/js/register.js`. The JS handles the NIM lookup (`/api/admin/roster/<nim>`), photo capture (`routes/register_photo_routes.py`, token) and NFC capture.
- Submit: `app.py:595` `POST /api/register`.
- Nav: `templates/app_base.html:28-41` holds `nav_groups`, `phone_tabs`, `phone_titles` and the pushed back link (`/admin/students`).
- Model `utils/models.py:24` `Student`: `nim` is **unique, NOT NULL**; `phone` is NOT NULL; `email` is NOT NULL.
- `utils/analytics.py:281-299` reads the angkatan from the NIM and counts active borrowers against the roster. Non-students must not break this.
- Schema changes are additive only (`create_all` creates new tables, never new columns on an existing table).

## Open design point (decide with the user before coding the model)
How to store non-students without breaking the code that expects `Student.nim`:
- **(a) Recommended, smallest:**
  - Keep them in `students` with a synthetic unique id in `nim`, for example `NM0001`. It never starts with 133, so the roster and angkatan code ignore it.
  - Add a new table `borrower_profiles (student_id FK unique, category, unit)` through `create_all`.
  - Kiosk, transactions, reminders and NFC binding then work unchanged.
  - Every NIM display and analytics query must skip or label non-students. Grep for `nim` in templates, JS and utils.
- **(b)** A separate table plus a polymorphic borrower in `Transaction`. This is a big refactor and needs a migration.
- Card rules for non-students: any NFC card is accepted, and the kiosk chip-fingerprint lock stays the same as for students. A card already bound to someone else is refused by the existing check.

## Remaining work (priority order)
1. Ask the user: (i) nav rename Peminjam vs keep Mahasiswa; (ii) storage option (a)/(b).
2. Restyle `register.html` + CSS to the new three-column layout and the phone layout. Behaviour stays the same.
3. Add the non-student route + template (or a `?kind=non` branch on `register.html`), the API (validation: category in the set, name required, email format required, unit optional, photo required where a camera exists, card required), the model and the tests.
4. Nav and Peminjam list tabs (per decision 1(i)). Update `phone_titles`, the pushed back link and `psheet` if needed.
5. Tests in `tests/` (non-student registration happy path plus validation; analytics ignores `NM…` ids). Then `scripts/check.sh` and a rebuild of the demo (`scripts/build_demo.py`, plus sample data in `demo/demo.js`).
6. Screenshot the real pages at 1360×768 and 390 and compare them with the mockup PNGs.
7. Commit (identity Naktekfis, no Claude co-author). Deploy only when the user asks (gate).

## Branch / working tree at handoff
- `main`, HEAD `2eaf404`. Untracked: `.claude/handoff/2026-12-17-analytics*`, `.playwright-mcp/`, this handoff and its folder. The Analitik page is already committed and deployed (see that handoff).

## Next command
`git status --short && sed -n 1,80p .claude/handoff/2026-12-17-registration/gen.py`, then ask the two questions in step 1.
