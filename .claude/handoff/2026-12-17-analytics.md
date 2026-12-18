# Handoff 2026-12-17: Analitik page (Lainnya ▸ Analitik)

> **Done 2026-12-17** (superseded): CSS committed 2eaf404; page 6aa4d12, deployed as v2026.12.17.7. Alarm columns = how it ended (user choice); PDF = window.print() (user choice), hidden in the Android app. Nothing below is open.

## Goal and user decisions
- New admin page **Analitik** under Lainnya, for the admin (Tendik) to read their own data. **One page, two tabs: Alat | Peminjam.**
- Mockup approved by the user ("udah bagus"): https://claude.ai/artifact/7SPK42Na44Ud4F2bBKjmDd (Design canvas "Analitik", slug `34222d0e-7dcf-4f6b-bf7c-fe1b0c83a5fc`). Six artboards: Station 1360, Desktop 1440, HP 390 × tab Alat/Peminjam. Data there is sample data (the Jetson only has 9 test transactions); tool types and the 91-NIM roster count are real.
- Report export: **PDF only**, as a "Laporan" block at the **bottom** of each tab (button "Unduh laporan PDF"). No CSV/Excel here.
- Period filter: 7 hari / 30 hari (default) / Semester / Semua + Dari/Sampai dates (desktop); chips + "Atur tanggal" (phone). Show "dibanding periode sebelumnya" deltas.
- Tab **Alat**: KPIs (peminjaman + delta, unit sedang dipinjam x/y, kali habis di rak, alarm); "Perlu perhatian" box (generated hints); Pemakaian per jenis (usage % of open hours 07–18 that a unit is out, habis di rak count, avg duration, late count; type with 0 units shows "Belum ada unit"); Waktu ramai heatmap (Sen–Jum × 07–17 WIB); Tren 8 minggu; unit paling sering / paling jarang dipinjam (incl. never borrowed); **Alarm per unit**.
- Tab **Peminjam**: KPIs (peminjam aktif of Daftar NIM, peminjam baru, % tepat waktu + delta, rata-rata lama); Peminjam teraktif; Paling sering terlambat (admin only, "a dari b"); Keaktifan per angkatan; Peminjaman terlama; Peminjam baru (first loan ever falls in period).
- User removed: "Sedang terlambat" list, "Dikembalikan orang lain", the "belum diverifikasi" column (interpretation, confirm if unsure).
- **Angkatan from NIM**: digits 4–5 → `"20" + nim[3:5]` (13323018 → 2023, 13324001 → 2024).
- Phone look (approved): period chips (horizontal scroll, square), segmented tabs sticky, 2×2 KPI grid with hairlines (not tappable, no chevrons), full-bleed sections split by an 8px cream rule, two-line rows (name + value, meta below, thin 4px bar full width), small sparse chart labels, full-width PDF button at the bottom. No page h1 on phone (title is in the bar).

## Branch / working tree
- `main`, uncommitted (approved by the user, not yet committed or deployed):
  - `static/css/pages.css`, `kiosk.css`, `phone-native.css`: Orbit logo smaller (admin 3rem→2.25rem, kiosk 3.5rem→2.625rem, phone 32→24px, negative margins dropped).
  - `static/css/phone-native.css`: `.ptop__title` `align-self: end; padding-bottom: 6px` so the phone page title sits on the logo wordmark's baseline (measured: both glyph bottoms at 35px in a 48px bar). Applies to every admin page.
- Mockup sources: `.claude/handoff/2026-12-17-analytics/` — `an.css` (the page CSS, ready to append to `static/css/pages.css`; the desktop part is plain, the phone part sits in `@media (max-width: 760px)` and in the app must be scoped like the rest of phone-native, e.g. `html[data-variant]`), `gen.py` (markup generator = the exact HTML structure for desktop and phone), `render.py` (renders real admin pages via test client for markup copying).

## Remaining work (priority order)
1. **Commit** the CSS changes above (identity Naktekfis, no Claude co-author per memory) — ask the user if it goes in the same commit as the page.
2. **Backend** `utils/analytics.py` (pure functions over SQLAlchemy queries, period args, previous-period deltas) + blueprint `routes/analytics_routes.py` (`create_analytics_blueprint(database, admin_required)`), JSON endpoint e.g. `/api/admin/analytics?tab=alat&start=&end=`. Hide soft-deleted students/tools in listings, keep them in history counts. UTC stored → WIB via `utils/helpers.py` for heatmap/dates.
3. **Page** `templates/admin_analytics.html` + `static/js/admin_analytics.js` on `app_base.html`; add `('Analitik', '/admin/analytics')` to the Lainnya nav group and phone `psheet-more`; phone title in `phone_titles`. Phone uses separate markup branches (see `gen.py` `phone_page` vs `desktop_page`) or CSS-only switching; desktop tables stay tables.
4. **PDF**: no PDF library is in requirements. Smallest path: print stylesheet + `window.print()` (no dependency, works on Jetson Py3.8). Server-side PDF (reportlab/weasyprint) only if the user wants a fixed file; ask before adding a dependency.
5. Tests (`tests/`, synthetic data): angkatan from NIM, usage %/habis-di-rak interval maths, period deltas, empty period. Then `scripts/check.sh`.
6. Rebuild the static demo (`scripts/build_demo.py`) so the page shows on Vercel; add sample data to `demo/demo.js` fake fetch.
7. Deploy via tag + `scripts/deploy_jetson.sh` only when the user asks (gate).

## Open points / caveats
- **Alarm "di luar sesi / saat sesi" is probably meaningless**: AGENTS.md says nothing alarms during a kiosk session, and `AlarmEvent` (tool_id, started_at, ended_at, ended_by, student_id) has no session field. Replace those columns with e.g. alarm count, how it ended (`ended_by`), last time. Tell the user.
- "Habis di rak" and "Pemakaian" must be derived from overlapping loan intervals per type within lab hours 07.00–18.00 WIB; define open hours as a constant and say so in the UI hint.
- "Perlu perhatian" hints: rule-based (usage ≥ 70% or habis ≥ N, alarms ≥ N, type with 0 units). Keep thresholds as constants.
- Real data is tiny (9 test loans), so test the page with seeded data; real student data is a gate (don't export it anywhere).
- Jetson SSH: `ssh tpt-jetson` (Cloudflare; first try can time out, retry). DB `~/tpt-rfid/instance/tpt_rfid.db`, open read-only (`?mode=ro`).

## Next command
`git diff --stat` (expect the 3 CSS files), then read `.claude/handoff/2026-12-17-analytics/gen.py` for the markup and start step 2.
