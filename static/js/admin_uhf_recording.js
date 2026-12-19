(function () {
    'use strict';
    const h = UI.h;
    const $ = function (id) { return document.getElementById(id); };
    const API = '/api/admin/uhf-recording';
    const ROWS = [1, 2, 3, 4];
    const STATUS_COLS = ['0x01', '0x02', '0x03', '0x04', '0xFB'];

    let tools = [];          // [{tool_id, name, epc, in_rack, row, x}]
    let rack = { rack_width_cm: 60, row_gap_cm: 10 };
    let last = {};           // last state response
    const seenCells = {};    // tool_id -> [tdA, tdB, tdLast]
    const keyTimers = {};

    function num(n) { return Number(n || 0).toLocaleString('id-ID'); }
    function dec(v, d) { return Number(v).toFixed(d).replace('.', ','); }
    function clock(sec) {
        const s = Math.max(0, Math.floor(sec || 0));
        const pad = function (n) { return String(n).padStart(2, '0'); };
        return pad(Math.floor(s / 3600)) + ':' + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60);
    }
    function size(bytes) {
        if (bytes >= 1048576) return dec(bytes / 1048576, 1) + ' MB';
        if (bytes >= 1024) return dec(bytes / 1024, 1) + ' kB';
        return bytes + ' B';
    }
    function wib(utc) {
        if (!utc) return '-';
        return new Date(utc).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    }
    function showError(message) {
        const box = $('rec-error');
        box.hidden = !message;
        box.textContent = message || '';
    }
    async function post(path, body) {
        const result = await UI.postJSON(API + path, body);
        if (!result.success) throw new Error(result.error || 'Permintaan gagal');
        return result;
    }

    // ---------- Layout ----------

    async function saveLayout(changes) {
        try { await post('/layout', changes); } catch (e) { UI.toast(e.message, 'danger'); }
    }
    function saveTool(t, fields) {
        const change = {};
        change[t.tool_id] = fields;
        return saveLayout({ tools: change });
    }
    function clamp(x) { return Math.round(Math.min(1, Math.max(0, x)) * 100) / 100; }

    function chip(t) {
        const text = h('span', { text: dec(t.x, 2) });
        const el = h('button', { type: 'button', class: 'rack__chip' }, t.name + ' ', text);
        function place() {
            el.style.left = (t.x * 100) + '%';
            text.textContent = dec(t.x, 2);
            el.setAttribute('aria-label', t.name + ', posisi ' + dec(t.x, 2) + '. Panah kiri/kanan menggeser 0,01; dengan Shift 0,1.');
            const cell = $('pos-' + t.tool_id);
            if (cell) cell.textContent = dec(t.x, 2);
        }
        let dragging = false;
        el.addEventListener('pointerdown', function (e) { dragging = true; el.setPointerCapture(e.pointerId); });
        el.addEventListener('pointermove', function (e) {
            if (!dragging) return;
            const rect = el.parentElement.getBoundingClientRect();
            t.x = clamp((e.clientX - rect.left) / rect.width);
            place();
        });
        function drop() {
            if (!dragging) return;
            dragging = false;
            saveTool(t, { x: t.x });
        }
        el.addEventListener('pointerup', drop);
        el.addEventListener('pointercancel', drop);
        el.addEventListener('keydown', function (e) {
            const step = e.shiftKey ? 0.1 : 0.01;
            if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
            e.preventDefault();
            t.x = clamp(t.x + (e.key === 'ArrowLeft' ? -step : step));
            place();
            clearTimeout(keyTimers[t.tool_id]);
            keyTimers[t.tool_id] = setTimeout(function () { saveTool(t, { x: t.x }); }, 400);
        });
        place();
        return el;
    }

    function renderRack() {
        const box = $('rack-rows');
        box.textContent = '';
        const gap = rack.row_gap_cm;
        ROWS.forEach(function (row) {
            const shelf = h('div', { class: 'rack__shelf' });
            tools.filter(function (t) { return t.in_rack && t.row === row; }).forEach(function (t) { shelf.appendChild(chip(t)); });
            box.appendChild(h('div', { class: 'rack__row' },
                h('div', { class: 'rack__label' },
                    h('strong', { text: 'Baris ' + row }),
                    h('span', { text: num(row * gap) + ' cm ke reader atas' }),
                    h('span', { text: num((ROWS.length + 1 - row) * gap) + ' cm ke reader bawah' })),
                shelf));
        });
    }

    function renderTools() {
        const body = $('tools-body');
        const q = $('tool-search').value.trim().toLowerCase();
        body.textContent = '';
        const shown = tools.filter(function (t) { return !q || t.name.toLowerCase().indexOf(q) >= 0 || t.epc.toLowerCase().indexOf(q) >= 0; });
        if (!shown.length) {
            body.appendChild(h('tr', null, h('td', { colspan: '9', class: 'empty', text: tools.length ? 'Tidak ada alat yang cocok.' : 'Belum ada alat terdaftar.' })));
            return;
        }
        shown.forEach(function (t) {
            const box = h('input', { type: 'checkbox', 'aria-label': 'Di rak: ' + t.name });
            box.checked = t.in_rack;
            box.addEventListener('change', function () {
                t.in_rack = box.checked;
                saveTool(t, { in_rack: t.in_rack });
                renderAll();
            });
            const pick = h('div', { class: 'rows-pick', role: 'radiogroup', 'aria-label': 'Baris untuk ' + t.name });
            ROWS.forEach(function (row) {
                const b = h('button', { type: 'button', role: 'radio', 'aria-checked': String(t.row === row), text: String(row) });
                b.addEventListener('click', function () {
                    t.row = row;
                    saveTool(t, { row: row });
                    renderAll();
                });
                pick.appendChild(b);
            });
            const cells = [h('td', { class: 'num' }), h('td', { class: 'num' }), h('td', { class: 'num' })];
            seenCells[t.tool_id] = cells;
            body.appendChild(h('tr', null,
                h('td', null, box), h('td', null, h('strong', { text: t.name })), h('td', null, pick),
                h('td', { class: 'num', id: 'pos-' + t.tool_id, text: t.in_rack ? dec(t.x, 2) : '–' }),
                h('td', null, h('code', { text: t.epc })), cells[0], cells[1], cells[2],
                h('td', { class: 'num', text: dec(t.limit_s, 1) + ' s' + (t.unreliable ? ' · tidak andal' : '') })));
        });
        renderSeen();
    }

    function renderAll() {
        renderRack();
        renderTools();
        $('rec-meta').textContent = metaText();
    }

    function renderSeen() {
        const seen = last.seen || {};
        Object.keys(seenCells).forEach(function (id) {
            const s = seen[id];
            const cells = seenCells[id];
            cells[0].textContent = s ? num(s.readers[0]) : '0';
            cells[1].textContent = s && s.readers.length > 1 ? num(s.readers[1]) : '0';
            cells[2].textContent = s ? dec(s.age_s, 1) + ' s' : 'belum pernah';
        });
    }

    async function loadTools() {
        const result = await UI.fetchJSON(API + '/tools');
        if (!result.success) { showError(result.error || 'Daftar alat gagal dimuat.'); return; }
        tools = result.tools;
        rack = { rack_width_cm: result.rack_width_cm, row_gap_cm: result.row_gap_cm };
        $('rack-width').value = rack.rack_width_cm;
        $('row-gap').value = rack.row_gap_cm;
        renderAll();
    }

    function bindRackInput(id, key) {
        $(id).addEventListener('change', function () {
            const v = Number($(id).value);
            if (!isFinite(v) || $(id).value === '') return;
            rack[key] = v;
            const change = {};
            change[key] = v;
            saveLayout(change);
            renderRack();
        });
    }

    function setAll(on) {
        const change = {};
        tools.forEach(function (t) { t.in_rack = on; change[t.tool_id] = { in_rack: on }; });
        saveLayout({ tools: change });
        renderAll();
    }

    // ---------- State ----------

    function metaText() {
        const inRack = tools.filter(function (t) { return t.in_rack; }).length;
        if (!last.file) return inRack + ' alat di rak';
        return [last.file, size(last.size), num(last.lines) + ' baris', inRack + ' alat di rak'].join(' · ');
    }

    function renderState(s) {
        last = s;
        const exp = s.experiment || {};
        window.ADMIN_IDLE_OFF = !!exp.active;
        $('experiment-bar').hidden = !exp.active;
        $('experiment-on').hidden = !!exp.active;
        if (exp.active) $('experiment-left').textContent = clock(exp.remaining_s);

        $('rec-dot').className = 'rec-dot' + (s.recording ? ' rec-dot--on' : '');
        $('sesi-h').textContent = s.recording ? 'Merekam · ' + clock(s.elapsed_s) : (s.file ? 'Berhenti · ' + clock(s.elapsed_s) : 'Tidak merekam');
        const toggle = $('rec-toggle');
        toggle.textContent = s.recording ? 'Stop rekaman' : 'Mulai rekaman';
        toggle.className = 'btn ' + (s.recording ? 'btn--danger' : 'btn--primary');
        $('rec-meta').textContent = metaText();
        showError(s.error ? 'Rekaman berhenti karena file tidak bisa ditulis: ' + s.error : '');
        if (s.recording && document.activeElement !== $('rec-label') && document.activeElement !== $('rec-note')) {
            $('rec-label').value = s.label || '';
            $('rec-note').value = s.note || '';
        }

        const meta = $('meta-body');
        meta.textContent = '';
        (s.readers || []).forEach(function (r) {
            const i = r.info;
            const hex = function (v) { return '0x' + Number(v).toString(16).toUpperCase().padStart(2, '0'); };
            meta.appendChild(h('tr', null, h('td', null, h('strong', { text: r.label })), h('td', { text: r.active_port || r.port || r.mode }),
                h('td', { text: i ? i.version.join('.') : '-' }), h('td', { text: i ? hex(i.reader_type) : '-' }),
                h('td', { text: i ? hex(i.protocols) : '-' }), h('td', { class: 'num', text: i ? i.power + ' dBm' : '-' }),
                h('td', { text: i ? hex(i.min_freq) + '–' + hex(i.max_freq) : '-' }),
                h('td', { class: 'num', text: i ? i.scan_time + ' (×100 ms)' : '-' })));
        });

        const counts = $('counts-body');
        counts.textContent = '';
        (s.counts || []).forEach(function (c, idx) {
            const status = c.status || {};
            let other = 0;
            Object.keys(status).forEach(function (k) { if (STATUS_COLS.indexOf(k) < 0) other += status[k]; });
            const row = h('tr', null, h('td', null, h('strong', { text: (s.readers[idx] || {}).label || String(idx) })), h('td', { class: 'num', text: num(c.total) }));
            STATUS_COLS.forEach(function (k) { row.appendChild(h('td', { class: 'num', text: num(status[k]) })); });
            row.appendChild(h('td', { class: 'num', text: num(other) }));
            row.appendChild(h('td', { class: 'num', text: num(c.no_response) }));
            row.appendChild(h('td', { class: 'num', text: num(c.reader_changes) }));
            counts.appendChild(row);
        });
        if (!counts.children.length) counts.appendChild(h('tr', null, h('td', { colspan: '10', class: 'empty', text: 'Belum ada rekaman.' })));
        $('unregistered').textContent = 'EPC tidak terdaftar tidak disimpan, hanya dihitung: ' + num(s.unregistered) + ' kali.';
        $('tail').textContent = (s.tail || []).join('\n');

        const events = $('event-list');
        events.textContent = '';
        (s.markers || []).forEach(function (m) {
            events.appendChild(h('li', null, h('span', { text: clock(m.elapsed_s) }), h('span', { text: m.text })));
        });
        renderSeen();
    }

    let wasRecording = null;
    let stateSeq = 0;  // bumped by Start/Stop so a poll sent before it cannot roll the button back
    async function refresh() {
        const seq = stateSeq;
        const s = await UI.fetchJSON(API + '/state');
        if (!s.success || seq !== stateSeq) return;
        renderState(s);
        if (wasRecording !== null && wasRecording !== s.recording) loadSessions();
        wasRecording = s.recording;
    }
    async function poll() {
        try { await refresh(); } catch (e) { /* next poll retries */ }
        setTimeout(poll, 1000);
    }

    // ---------- Sessions ----------

    const REASONS = { stop: 'Stop', size: 'otomatis (batas ukuran/waktu)', interrupted: 'terhenti (restart)', recording: 'sedang merekam' };

    // The Android app's WebView refuses downloads.
    const IN_APP = !!(window.TptNative && typeof window.TptNative.postMessage === 'function');

    async function loadSessions() {
        const body = $('sessions-body');
        let result;
        try { result = await UI.fetchJSON(API + '/sessions'); } catch (e) { return; }
        if (!result.success) return;
        body.textContent = '';
        result.sessions.forEach(function (f) {
            body.appendChild(h('tr', null, h('td', { text: f.file }), h('td', { text: f.label || '-' }), h('td', { text: wib(f.started_utc) }),
                h('td', { class: 'num', text: f.duration_s === null ? '-' : clock(f.duration_s) }), h('td', { class: 'num', text: num(f.lines) }),
                h('td', { class: 'num', text: size(f.size) }), h('td', { text: REASONS[f.stop_reason] || f.stop_reason }),
                h('td', null, IN_APP ? h('span', { class: 'muted', text: 'Unduh dari PC' })
                    : h('a', { href: API + '/sessions/' + encodeURIComponent(f.file), download: f.file, text: 'Unduh' }))));
        });
        if (!body.children.length) body.appendChild(h('tr', null, h('td', { colspan: '8', class: 'empty', text: 'Belum ada sesi tersimpan.' })));
    }

    // ---------- Actions ----------

    $('rec-toggle').addEventListener('click', async function () {
        const btn = this;
        const stopping = !!last.recording;
        btn.disabled = true;
        btn.textContent = stopping ? 'Menghentikan…' : 'Memulai…';
        stateSeq++;
        try {
            if (stopping) await post('/stop', {});
            else await post('/start', { label: $('rec-label').value, note: $('rec-note').value });
        } catch (e) { UI.toast(e.message, 'danger'); }
        // Show the server's state before the button can be tapped again.
        stateSeq++;
        try { await refresh(); } catch (e) { /* the next poll retries */ }
        btn.disabled = false;
    });
    ['rec-label', 'rec-note'].forEach(function (id) {
        $(id).addEventListener('change', function () {
            if (!last.recording) return;
            post('/label', { label: $('rec-label').value, note: $('rec-note').value }).catch(function (e) { UI.toast(e.message, 'danger'); });
        });
    });
    $('event-form').addEventListener('submit', async function (e) {
        e.preventDefault();
        const input = $('event-text');
        try {
            await post('/event', { text: input.value });
            input.value = '';
        } catch (err) { UI.toast(err.message, 'danger'); }
    });
    $('all-on').addEventListener('click', function () { setAll(true); });
    $('all-off').addEventListener('click', function () { setAll(false); });
    $('tool-search').addEventListener('input', renderTools);
    bindRackInput('rack-width', 'rack_width_cm');
    bindRackInput('row-gap', 'row_gap_cm');

    const dialog = $('experiment-dialog');
    $('experiment-on').addEventListener('click', function () {
        $('experiment-error').textContent = '';
        $('experiment-pin').value = '';
        dialog.showModal();
    });
    $('experiment-cancel').addEventListener('click', function () { dialog.close(); });
    $('experiment-form').addEventListener('submit', async function (e) {
        e.preventDefault();
        try {
            await post('/experiment', { pin: $('experiment-pin').value, minutes: Number($('experiment-minutes').value) });
            dialog.close();
        } catch (err) { $('experiment-error').textContent = err.message; }
    });
    $('experiment-off').addEventListener('click', async function () {
        try { await post('/experiment/stop', {}); } catch (e) { UI.toast(e.message, 'danger'); }
    });

    loadTools();
    loadSessions();
    poll();
})();
