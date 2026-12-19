/*
 * Keamanan: camera condition chip, the opened clip (inline player, from
 * Alat/Home via #clip-<event id> or "Putar klip"), recent events with filter
 * chips, and clip storage usage. Nothing here needs acknowledging: a
 * "Diambil tanpa izin" event ends by itself when the tool is back on the rack.
 */
(function () {
    'use strict';
    const h = UI.h;
    const $ = function (id) { return document.getElementById(id); };
    const labels = {
        disabled: 'Pemantauan kamera dinonaktifkan', warming_up: 'Memeriksa kamera…',
        healthy: 'Kamera normal', unavailable: 'Kamera tidak tersedia',
        suspected_obstruction: 'Dugaan kamera tertutup',
        camera_unavailable: 'Kamera tidak tersedia',
        camera_suspected_obstruction: 'Dugaan kamera tertutup',
    };
    const clipGone = {
        recording: 'Klip sedang direkam', camera_unavailable: 'Kamera tidak tersedia',
        storage_full: 'Penyimpanan penuh', deleted_for_space: 'Klip dihapus (penyimpanan penuh)',
    };
    const ENDED = { returned: 'Kembali ke rak', late_identify: 'Dicatat sebagai pinjaman', admin: 'Ditutup admin' };

    // Event times are UTC ISO strings: "18 Des, 14.20" / "14.20.03" in WIB.
    const PARTS = new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', day: 'numeric', month: 'short',
        hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
    function parts(value) {
        const o = {};
        PARTS.formatToParts(new Date(value)).forEach(function (p) { o[p.type] = p.value; });
        return o;
    }
    function shortDate(value) {
        if (!value) return '-';
        const p = parts(value);
        return p.day + ' ' + p.month.replace('.', '') + ', ' + p.hour + '.' + p.minute;
    }
    function clock(value, seconds) {
        const p = parts(value);
        return p.hour + '.' + p.minute + (seconds ? '.' + p.second : '');
    }
    function hasClip(event) {
        const c = event.clip || {};
        return c.status === 'captured' && c.offsets && c.offsets.length;
    }

    // ---------- Inline player: frames are JPEGs at offsets (s) from the event, played in real time. ----------
    const P = { offsets: [], index: 0, playing: false, timer: null, base: '' };
    function show(i) {
        P.index = i;
        $('kev-img').src = P.base + i;
        $('kev-seek').value = String(i);
        const t = P.offsets[i];
        $('kev-t').textContent = (t < 0 ? '−' : '+') + Math.abs(t).toFixed(0) + ' s';
    }
    function stop() { P.playing = false; clearTimeout(P.timer); $('kev-toggle').textContent = 'Putar'; }
    function play() {
        if (P.index >= P.offsets.length - 1) show(0);
        P.playing = true;
        $('kev-toggle').textContent = 'Jeda';
        (function next() {
            const i = P.index + 1;
            if (!P.playing || i >= P.offsets.length) return stop();
            P.timer = setTimeout(function () { show(i); next(); }, (P.offsets[i] - P.offsets[i - 1]) * 1000);
        })();
    }
    $('kev-toggle').addEventListener('click', function () { P.playing ? stop() : play(); });
    $('kev-seek').addEventListener('input', function () { stop(); show(Number($('kev-seek').value)); });

    let openedId = null;
    function openEvent(event, alarm, from) {
        openedId = event.event_id;
        stop();
        const name = event.tool_name || 'Alat #' + event.tool_id;
        $('kev-from').textContent = from;
        $('kev-title').textContent = name;
        const ended = alarm && alarm.ended_at;
        $('kev-state').textContent = '';
        $('kev-state').append(
            h('div', { class: 'ustate__t' }, h('span', { class: 'unit-mark unit-mark--missing', 'aria-hidden': 'true' }), 'Diambil tanpa izin'),
            h('p', { class: 'num', text: 'Sejak ' + shortDate(event.started_at) + '. ' +
                (ended ? (ENDED[alarm.ended_by] || 'Selesai') + ' ' + UI.formatWibDate(alarm.ended_at, true) + '.' : 'Belum terbaca lagi di rak.') }),
            h('p', { class: 'muted', text: 'Kejadian ini selesai sendiri saat alat kembali ke rak.' }));
        const offs = event.clip.offsets;
        const start = new Date(new Date(event.started_at).getTime() + offs[0] * 1000);
        const end = new Date(new Date(event.started_at).getTime() + offs[offs.length - 1] * 1000);
        const photo = event.photo_status === 'captured'
            ? h('a', { href: '/api/admin/security/events/' + event.event_id + '/photo', 'data-lightbox': name + ' · ' + shortDate(event.started_at), text: 'Lihat foto' })
            : '-';
        $('kev-dl').textContent = '';
        $('kev-dl').append(
            h('div', null, h('dt', { text: 'Klip' }), h('dd', { class: 'num', text: clock(start, true) + ' - ' + clock(end, true) })),
            h('div', null, h('dt', { text: 'Foto saat keluar' }), h('dd', null, photo)));
        P.offsets = offs;
        P.base = '/api/admin/security/events/' + event.event_id + '/clip/';
        offs.forEach(function (_, i) { new Image().src = P.base + i; });  // preload
        $('kev-seek').max = String(offs.length - 1);
        // Red mark where the tool left (offset 0) on the seek track.
        const span = offs[offs.length - 1] - offs[0];
        const at = span > 0 ? (0 - offs[0]) / span * 100 : 0;
        $('kev-mark').style.left = at + '%';
        $('kev-out').textContent = 'Alat keluar ' + clock(event.started_at, true);
        $('kev-out').style.setProperty('--at', at + '%');
        $('kev-img').alt = 'Klip kamera rak, ' + name + ' keluar dari rak';
        $('kev-stamp').textContent = 'Kamera rak · ' + shortDate(start);
        $('kev-len').textContent = '0.' + String(Math.round(span)).padStart(2, '0');
        $('kev').hidden = false;
        show(0);
        render();
    }

    // ---------- Event list ----------
    let data = null;
    let filter = '';
    $('kchips').addEventListener('click', function (e) {
        const b = e.target.closest('button');
        if (!b) return;
        filter = b.dataset.kind;
        $('kchips').querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        render();
    });

    // Rows: one per stored event, plus markers that never got a camera record.
    function rows() {
        const alarmMap = {};
        (data.alarms || []).forEach(function (a) { alarmMap[a.alarm_id] = a; });
        const seen = {};
        const out = (data.events || []).map(function (event) {
            if (event.alarm_id) seen[event.alarm_id] = true;
            return { event: event, alarm: alarmMap[event.alarm_id], taken: event.kind === 'tool_alarm' };
        });
        (data.alarms || []).forEach(function (alarm) {
            if (!seen[alarm.alarm_id]) out.push({ event: null, alarm: alarm, taken: true });
        });
        return out;
    }

    function clipCell(r) {
        const e = r.event;
        if (!e) return h('span', { class: 'muted', text: '-' });
        if (e.event_id === openedId) return h('span', { class: 'kopen', text: 'Sedang dibuka' });
        if (r.taken && hasClip(e)) {
            return h('a', { href: '#clip-' + e.event_id, text: 'Putar klip', onclick: function (ev) {
                ev.preventDefault();
                history.replaceState(null, '', '#clip-' + e.event_id);
                openEvent(e, r.alarm, 'Dibuka dari daftar');
                $('kev').scrollIntoView({ block: 'start', behavior: 'smooth' });
            } });
        }
        if (e.photo_status === 'captured') {
            return h('a', { href: '/api/admin/security/events/' + e.event_id + '/photo',
                'data-lightbox': (r.taken ? e.tool_name : labels[e.kind]) + ' · ' + shortDate(e.started_at), text: 'Lihat foto' });
        }
        const c = (e.clip || {}).status;
        return h('span', { class: 'muted', text: clipGone[c] || '-' });
    }

    function stateCell(r) {
        if (r.taken) {
            const a = r.alarm;
            if (a && a.ended_at) return h('span', { text: (ENDED[a.ended_by] || 'Selesai') + ' ' + UI.formatWibTime(a.ended_at) });
            return h('span', { class: 'status status--danger', text: 'Belum kembali' });
        }
        const e = r.event;
        return h('span', { text: e.recovered_at ? 'Pulih ' + clock(e.recovered_at) : 'Masih terjadi' });
    }

    function render() {
        if (!data) return;
        const all = rows();
        const taken = all.filter(function (r) { return r.taken; }).length;
        $('kc-all').textContent = all.length;
        $('kc-taken').textContent = taken;
        $('kc-camera').textContent = all.length - taken;
        const body = $('security-events');
        body.textContent = '';
        all.filter(function (r) { return !filter || (filter === 'taken') === r.taken; }).forEach(function (r) {
            const e = r.event;
            const name = r.taken ? (e ? e.tool_name : r.alarm.tool_name) || 'Alat' : labels[e.kind] || e.kind;
            const when = e ? shortDate(e.started_at) : UI.formatWibDate(r.alarm.started_at, true);
            body.appendChild(h('tr', e && e.event_id === openedId ? { class: 'row--sel' } : null,
                h('td', null, h('span', { class: 'kev-name' },
                    h('span', { class: 'unit-mark unit-mark--' + (r.taken ? 'missing' : 'cam'), 'aria-hidden': 'true' }),
                    h('span', null, h('strong', { text: name }), h('span', { class: 'sub', text: r.taken ? 'Diambil tanpa izin' : 'Kamera' })))),
                h('td', { class: 'num', text: when }),
                h('td', null, clipCell(r)),
                h('td', null, stateCell(r))));
        });
        if (!body.children.length) body.appendChild(h('tr', null, h('td', { colspan: '4', class: 'empty', text: 'Belum ada kejadian keamanan.' })));
    }

    function renderStorage(s) {
        if (!s || !s.limit) return;
        const mb = function (b) { return (b / 1048576).toLocaleString('id-ID', { maximumFractionDigits: b < 10485760 ? 1 : 0 }); };
        $('kstore-n').textContent = mb(s.used) + ' dari ' + mb(s.limit) + ' MB';
        $('kstore-bar').style.width = Math.min(100, s.used / s.limit * 100) + '%';
        $('kstore').hidden = false;
    }

    let openedHash = false;
    let refreshing = false;
    async function refresh() {
        if (refreshing) return;
        refreshing = true;
        try {
            const result = await UI.fetchJSON('/api/admin/security');
            if (!result.success) throw new Error(result.error || 'Data tidak dapat dimuat');
            const message = $('security-error');
            message.hidden = !result.evidence_storage_error;
            message.textContent = 'Penyimpanan dokumentasi bermasalah; penyimpanan akan dicoba kembali.';
            $('security-condition-text').textContent = labels[result.condition] || result.condition;
            $('security-condition').classList.toggle('kcam--bad', result.condition !== 'healthy');
            data = result;
            renderStorage(result.storage);
            if (!openedHash && location.hash.indexOf('#clip-') === 0) {
                // Link from Alat / Home: open that clip once.
                const id = location.hash.slice(6);
                const ev = (result.events || []).filter(function (x) { return x.event_id === id && hasClip(x); })[0];
                if (ev) {
                    openedHash = true;
                    const alarm = (result.alarms || []).filter(function (a) { return a.alarm_id === ev.alarm_id; })[0];
                    openEvent(ev, alarm, 'Dibuka dari Alat');
                    return;
                }
            }
            render();
        } catch (error) {
            const message = $('security-error');
            message.textContent = 'Data keamanan gagal dimuat. Periksa koneksi atau masuk kembali sebagai admin.';
            message.hidden = false;
        } finally { refreshing = false; }
    }
    refresh();
    setInterval(refresh, 5000);
})();
