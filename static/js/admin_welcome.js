/*
 * /admin (Home): today's date, one compact item per "Diambil tanpa izin"
 * marker with its clip, three counters (dipinjam, terlambat, di rak), the
 * open loans (late first, at most 5) and device state. Polls every 10 s.
 */
(function (root) {
    'use strict';

    // Pure: "kembali 3 jam lagi" / "terlambat 2 jam" from a naive WIB timestamp ("2026-12-11T14:58:00").
    function dueText(dueWib, nowMs) {
        const due = Date.parse(String(dueWib || '').slice(0, 19) + '+07:00');
        if (isNaN(due)) return '';
        const mins = Math.round((due - nowMs) / 60000);
        const a = Math.max(1, Math.abs(mins));
        const span = a < 60 ? a + ' menit' : a < 1440 ? Math.round(a / 60) + ' jam' : Math.round(a / 1440) + ' hari';
        return mins >= 0 ? 'kembali ' + span + ' lagi' : 'terlambat ' + span;
    }

    if (typeof document === 'undefined') {
        root.AdminWelcome = { dueText: dueText };
        return;
    }

    const UI = window.UI;
    const POLL_MS = 10000;
    const CONDITIONS = {
        disabled: 'Dinonaktifkan', warming_up: 'Memeriksa…', healthy: 'Normal', unavailable: 'Tidak tersedia',
        suspected_obstruction: 'Dugaan tertutup / cahaya kurang', camera_unavailable: 'Tidak tersedia',
        camera_suspected_obstruction: 'Dugaan tertutup / cahaya kurang',
    };
    const $ = function (id) { return document.getElementById(id); };

    $('hero-date').textContent = new Intl.DateTimeFormat('id-ID', {
        timeZone: 'Asia/Jakarta', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
    }).format(new Date());

    // Resolves to the response, or null after a redirect to the login page.
    async function get(url) {
        const res = await UI.fetchJSON(url);
        if (res.error === 'Unauthorized') {
            window.location.href = '/admin/login';
            return null;
        }
        if (!res.success) throw new Error(res.error || 'Data tidak dapat dimuat');
        return res;
    }

    // The tile turns red/amber only while its count is above zero.
    function setStat(id, n) {
        $(id).textContent = n;
        $(id).parentNode.classList.toggle('stat--on', n > 0);
    }

    function renderAlerts(markers, tools) {
        const borrowed = tools.filter(function (t) { return t.status === 'borrowed'; });
        const overdue = borrowed.filter(function (t) { return t.is_overdue; });
        const onRack = tools.filter(function (t) { return t.status === 'available' && t.presence === 'present'; });
        setStat('stat-borrowed', borrowed.length);
        setStat('stat-overdue', overdue.length);
        $('stat-rack').textContent = onRack.length + ' / ' + tools.length;
        renderMarkers(markers);
        renderLoans(borrowed);
    }

    // Passive: a marker clears by itself when the tool is read on the rack.
    function renderMarkers(markers) {
        const box = $('dash-flags');
        box.textContent = '';
        markers.forEach(function (m) {
            box.append(UI.h('a', { class: 'dash-flag', href: m.clip_url || '/admin/monitor' },
                UI.h('span', { class: 'unit-mark unit-mark--missing', 'aria-hidden': 'true' }),
                UI.h('span', { class: 'dash-flag__text' },
                    UI.h('span', null, UI.h('strong', { text: m.name }), ' diambil tanpa izin'),
                    UI.h('span', { class: 'sub', text: 'sejak ' + m.since + ' · hilang sendiri saat kembali ke rak' })),
                UI.h('span', { class: 'dash-flag__go', text: m.clip_url ? 'Lihat klip ›' : 'Lihat alat ›' })));
        });
    }

    const MAX_LOANS = 5;
    function renderLoans(borrowed) {
        const list = $('dash-loans');
        const rows = borrowed.slice().sort(function (a, b) {
            return (b.is_overdue - a.is_overdue) || String(a.due_at || '').localeCompare(String(b.due_at || ''));
        });
        list.textContent = '';
        $('dash-loans-all').textContent = borrowed.length > MAX_LOANS ? 'Lihat semua (' + borrowed.length + ')' : 'Lihat semua';
        if (!rows.length) {
            list.append(UI.h('li', { class: 'dash-loans__empty', text: 'Semua alat ada di rak.' }));
            return;
        }
        const now = Date.now();
        rows.slice(0, MAX_LOANS).forEach(function (t) {
            list.append(UI.h('li', null, UI.h('a', { href: $('dash-loans-all').getAttribute('href') },
                UI.h('span', null, UI.h('strong', { text: t.name }), UI.h('span', { class: 'sub', text: t.borrower_name || '' })),
                UI.h('span', { class: 'dash-loans__due' + (t.is_overdue ? ' dash-loans__due--late' : ''), text: dueText(t.due_at, now) }))));
        });
    }

    function renderDevices(devices, security) {
        const reader = devices.reader || {};
        $('dev-reader').textContent = reader.mode === 'mock' ? 'Simulasi' : (reader.connected ? 'Terhubung' : 'Tidak terhubung');
        $('dev-nfc').textContent = (devices.nfc || {}).mode === 'mock' ? 'Simulasi' : ((devices.nfc || {}).connected ? 'Terhubung' : 'Tidak terhubung');
        $('dev-camera').textContent = (devices.camera || {}).running ? 'Aktif' : 'Tidak aktif';
        $('dev-condition').textContent = CONDITIONS[security.condition] || security.condition || '–';
    }

    async function refresh() {
        try {
            const results = await Promise.all([
                get('/api/admin/markers'), get('/api/admin/tools_status'),
                get('/api/devices/status'), get('/api/admin/security'),
            ]);
            if (results.indexOf(null) !== -1) return;
            renderAlerts(results[0].markers || [], results[1].tools || []);
            renderDevices(results[2], results[3]);
            UI.loadNotice('dash-error', '');
        } catch (e) {
            UI.loadNotice('dash-error', 'Data Home belum dapat dimuat.', refresh);
        }
    }

    refresh();
    setInterval(refresh, POLL_MS);
})(typeof window !== 'undefined' ? window : globalThis);
