/*
 * Kiosk screen (design D): polls /api/kiosk/state every second and shows one
 * screen per kiosk state (idle / unknown_card, qr_nim / qr_wait, session /
 * summary) plus the alarm. The kiosk logic runs server-side; this page only
 * shows it and sends "Selesai" / "Bukan saya" / admin alarm acknowledge.
 */
(function () {
    'use strict';

    const UI = window.UI;
    const h = UI.h;

    const POLL_MS = 500;
    const DEVICE_POLL_MS = 5000;
    const REASON_SHOW_MS = 8000;
    const STATES = ['idle', 'unknown_card', 'qr_nim', 'qr_wait', 'session', 'summary'];

    // unknown_card reasons with their own title and line.
    const UNKNOWN = {
        experiment: ['Peminjaman ditutup sementara', 'Rak sedang dipakai untuk pengukuran. Silakan bertemu Pak Indra.'],
        not_registered: ['NIM belum terdaftar', 'Silakan hubungi Pak Indra untuk mendaftar.'],
        qr_rejected: ['QR tidak berlaku', 'QR sudah dipakai atau kedaluwarsa. Ketuk QR login lagi.'],
    };

    const REASONS = {
        cancelled: 'Sesi dibatalkan. Tidak ada alat yang tercatat.',
    };

    // Unit mark kinds, in legend order.
    const MARKS = [
        ['present', 'di rak'],
        ['borrowed', 'dipinjam'],
        ['overdue', 'terlambat'],
        ['missing', 'hilang'],
        ['unknown', 'belum terbaca'],
    ];

    const $ = function (id) { return document.getElementById(id); };

    let lastState = null;
    let lastBoardKey = '';
    let lastListsKey = '';
    let lastAlarmKey = '';
    let reasonShownAt = 0;
    let summaryExitTimer = null;
    let summaryExpiredAt = null;
    let alarmIds = [];
    const closedAlarms = {};   // alarm_id -> true once "Tutup" was pressed
    let serverDown = false;
    let devices = null;
    let lastBannersKey = '';
    let experiment = false;   // admin experiment mode: no sessions, no alarms
    let toolInfo = {};   // tool_id -> {photo, typeName} from the last board
    let rackGroups = [];   // the last board, for the detail box
    let detailName = null;   // tool type shown in the detail box

    // ---------- Clock ----------

    const timeFmt = new Intl.DateTimeFormat('id-ID', {
        timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit', hour12: false,
    });

    function tickClock() {
        const text = timeFmt.format(new Date()).replace(':', '.');
        document.querySelectorAll('[data-clock]').forEach(function (el) {
            if (el.textContent !== text) el.textContent = text;
        });
    }

    // ---------- Banners ----------

    function renderBanners() {
        const box = $('banners');
        const key = JSON.stringify([serverDown, experiment, devices && devices.reader && devices.reader.connected, devices && devices.reader && devices.reader.mode, devices && devices.nfc && devices.nfc.connected]);
        if (key === lastBannersKey) return;
        lastBannersKey = key;
        box.textContent = '';
        if (serverDown) {
            box.appendChild(h('div', { class: 'bar bar--danger', role: 'alert' },
                'Data belum dapat diperbarui. Tunggu koneksi pulih sebelum mengambil atau mengembalikan alat. Mencoba kembali otomatis…'));
            return;
        }
        if (experiment) {
            box.appendChild(h('div', { class: 'bar bar--warn', role: 'status' },
                'Mode eksperimen aktif. Peminjaman ditutup sementara untuk pengukuran; alarm alat dimatikan.'));
        }
        if (!devices) return;
        const r = devices.reader || {};
        const n = devices.nfc || {};
        if (r.mode && r.mode !== 'mock' && r.connected === false) {
            box.appendChild(h('div', { class: 'bar bar--warn', role: 'status' },
                'Pembaca RFID tidak terhubung. Peminjaman dan pengembalian belum tercatat sampai pembaca tersambung kembali.'));
        }
        if (n.connected === false) {
            box.appendChild(h('div', { class: 'bar bar--warn', role: 'status' },
                'Pembaca KTM tidak terhubung. Sesi baru belum dapat dibuka. Silakan bertemu Pak Indra.'));
        }
    }

    async function pollDevices() {
        try {
            const data = await UI.fetchJSON('/api/devices/status');
            devices = data.success ? data : null;
        } catch (e) {
            devices = null;
        }
        renderBanners();
        setTimeout(pollDevices, DEVICE_POLL_MS);
    }

    // ---------- Tool photos and unit marks ----------

    function initials(name) {
        const words = String(name || '').trim().split(/\s+/).filter(Boolean);
        if (!words.length) return '';
        if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
        return (words[0][0] + words[1][0]).toUpperCase();
    }

    function toolPhoto(url, name, size) {
        const tile = h('div', { class: 'tool-photo tool-photo--' + size });
        const fallback = function () {
            tile.textContent = '';
            tile.appendChild(h('span', { class: 'tool-photo__initials', 'aria-hidden': 'true', text: initials(name) }));
        };
        if (url) {
            const img = h('img', { src: url, alt: 'Foto ' + name, loading: 'lazy' });
            img.onerror = fallback;
            tile.appendChild(img);
        } else {
            fallback();
        }
        return tile;
    }

    function markOf(u) {
        if (u.status === 'borrowed') {
            if (u.is_overdue) return 'overdue';
            return 'borrowed';
        }
        if (u.status === 'available') {
            if (u.presence === 'present') return 'present';
            if (u.presence === 'missing') return 'missing';
        }
        return 'unknown';
    }

    function markTitle(u, kind) {
        const label = MARKS.filter(function (m) { return m[0] === kind; })[0][1];
        let text = u.name + ': ' + label;
        if (u.borrower_name) text += ' (' + u.borrower_name + ')';
        if (u.due_at) text += ', batas ' + UI.formatWibDate(u.due_at, true);
        return text;
    }

    function summarize(board) {
        const used = {};
        let present = 0;
        let total = 0;
        const groups = board.map(function (g) {
            const marks = g.units.map(function (u) {
                const kind = markOf(u);
                used[kind] = true;
                return { kind: kind, title: markTitle(u, kind) };
            });
            const n = function (kind) { return marks.filter(function (m) { return m.kind === kind; }).length; };
            present += n('present');
            total += marks.length;
            return {
                name: g.type_name,
                photo: g.photo_url,
                units: g.units,
                marks: marks,
                present: n('present'),
                overdue: n('overdue'),
                missing: n('missing'),
            };
        });
        return { groups: groups, used: used, present: present, total: total };
    }

    function unitsEl(marks, small) {
        const row = h('div', { class: 'units' + (small ? ' units--sm' : '') });
        marks.forEach(function (m) {
            row.appendChild(h('span', { class: 'unit-mark unit-mark--' + m.kind, title: m.title, role: 'img', 'aria-label': m.title }));
        });
        return row;
    }

    function countEl(g) {
        let text = g.present + ' dari ' + g.marks.length;
        let kind = '';
        if (g.overdue) {
            text += ' · ' + g.overdue + ' terlambat';
            kind = ' count--warn';
        }
        if (g.missing) {
            text += ' · ' + g.missing + ' hilang';
            kind = ' count--danger';
        }
        return h('div', { class: 'count' + kind, text: text });
    }

    // During a session a late unit reads as "dipinjam": the student sees no late marks (design 2026-11-29).
    function sessionMarks(marks) {
        return marks.map(function (m) {
            return m.kind === 'overdue' ? { kind: 'borrowed', title: m.title.replace(': terlambat', ': dipinjam') } : m;
        });
    }

    // ---------- Detail box: every unit of one tool, opened from the Home rack ----------

    function unitStatus(u, kind) {
        const who = function () {
            let t = u.borrower_name || '';
            if (u.due_at) t += (t ? ' · ' : '') + 'batas ' + UI.formatWibDate(u.due_at, true);
            return t;
        };
        if (kind === 'present') return ['Di rak', '', ''];
        if (kind === 'borrowed') return ['Dipinjam', '', who()];
        if (kind === 'overdue') return ['Terlambat', ' status--warn', who()];
        if (kind === 'missing') return ['Hilang', ' status--danger', 'Tidak terbaca di rak'];
        return ['Belum terbaca', ' status--muted', ''];
    }

    function renderDetail() {
        const g = rackGroups.filter(function (x) { return x.name === detailName; })[0];
        const dlg = $('kdetail');
        if (!g) { if (dlg.open) dlg.close(); return; }
        const head = $('kdetail-head');
        head.textContent = '';
        head.appendChild(toolPhoto(g.photo, g.name, 'sm'));
        head.appendChild(h('div', null,
            h('h2', { id: 'kdetail-title', text: g.name }),
            h('p', { text: g.present + ' dari ' + g.marks.length + ' di rak' })));
        const list = $('kdetail-list');
        list.textContent = '';
        g.units.forEach(function (u, i) {
            const kind = g.marks[i].kind;
            const st = unitStatus(u, kind);
            list.appendChild(h('li', null,
                h('span', { class: 'unit-mark unit-mark--' + kind, 'aria-hidden': 'true' }),
                h('span', { class: 'kdetail__unit', text: '#' + (u.unit_no || i + 1) }),
                h('span', { class: 'kdetail__status' },
                    h('span', { class: 'status' + st[1], text: st[0] }),
                    st[2] ? h('span', { class: 'sub', text: st[2] }) : null)));
        });
    }

    function openDetail(name) {
        detailName = name;
        renderDetail();
        const dlg = $('kdetail');
        if (!dlg.open) dlg.showModal();
    }

    function closeDetail() {
        detailName = null;
        if ($('kdetail').open) $('kdetail').close();
    }

    function legendInto(box, used) {
        box.textContent = '';
        MARKS.forEach(function (m) {
            if (m[0] !== 'present' && !used[m[0]]) return;
            box.appendChild(h('span', { class: 'legend__item' },
                h('span', { class: 'unit-mark unit-mark--' + m[0], 'aria-hidden': 'true' }), m[1]));
        });
    }

    // ---------- Board (idle list + session grid) ----------

    function renderBoard(board) {
        const key = JSON.stringify(board);
        if (key === lastBoardKey) return;
        lastBoardKey = key;

        toolInfo = {};
        board.forEach(function (g) {
            g.units.forEach(function (u) {
                toolInfo[String(u.tool_id)] = { photo: g.photo_url, typeName: g.type_name };
            });
        });

        const sum = summarize(board);
        const countText = sum.present + ' dari ' + sum.total + ' unit';
        $('rack-count').textContent = countText;
        $('grid-count').textContent = countText;

        const list = $('rack-list');
        const grid = $('rack-grid');
        list.textContent = '';
        grid.textContent = '';
        if (!sum.groups.length) {
            list.appendChild(h('li', { class: 'empty', text: 'Belum ada alat terdaftar.' }));
            grid.appendChild(h('li', { class: 'empty', text: 'Belum ada alat terdaftar.' }));
        }
        sum.groups.forEach(function (g) {
            const btn = h('button', { type: 'button', class: 'rack-item rack-item--btn', 'aria-haspopup': 'dialog' },
                toolPhoto(g.photo, g.name, 'sm'),
                h('span', { class: 'rack-item__text' },
                    h('span', { class: 'rack-item__name', text: g.name }),
                    unitsEl(g.marks, false),
                    countEl(g)));
            btn.addEventListener('click', function () { openDetail(g.name); });
            list.appendChild(h('li', null, btn));
            grid.appendChild(h('li', { class: 'rack-tile' },
                toolPhoto(g.photo, g.name, 'md'),
                h('div', { class: 'rack-tile__name', text: g.name }),
                unitsEl(sessionMarks(g.marks), true)));
        });
        legendInto($('rack-legend'), sum.used);
        const gridUsed = Object.assign({}, sum.used);
        if (gridUsed.overdue) { gridUsed.borrowed = true; delete gridUsed.overdue; }
        legendInto($('grid-legend'), gridUsed);
        rackGroups = sum.groups;
        if (detailName) renderDetail();
    }

    // ---------- Log of this session ----------

    function logRow(it, returned) {
        const info = toolInfo[String(it.tool_id)] || {};
        let meta = returned ? 'Dikembalikan' : 'Diambil';
        if (!returned && it.due_at) meta += ' · kembalikan paling lambat ' + UI.formatWibDay(it.due_at);
        if (it.late_identify) meta += ' · dicatat setelah alarm';
        return h('li', { class: 'txn' },
            toolPhoto(info.photo, info.typeName || it.tool_name, 'lg'),
            h('div', { class: 'txn__text' },
                h('div', { class: 'txn__name', text: it.tool_name }),
                h('div', { class: 'txn__meta' + (returned ? ' txn__meta--muted' : ''), text: meta })),
            h('span', { class: 'txn__time num', text: it.at ? UI.formatWibTime(it.at) : '' }));
    }

    function renderLists(s, summary) {
        const borrowed = s.borrowed || [];
        const returned = s.returned || [];
        const name = (s.student && s.student.name) || '';
        const key = JSON.stringify([summary, name, borrowed, returned, Object.keys(toolInfo).length]);
        if (key === lastListsKey) return;
        lastListsKey = key;

        const rows = borrowed.map(function (it) { return { it: it, returned: false }; })
            .concat(returned.map(function (it) { return { it: it, returned: true }; }))
            .sort(function (a, b) { return String(b.it.at || '').localeCompare(String(a.it.at || '')); });
        const box = $('ses-lists');
        box.textContent = '';
        box.appendChild(h('h1', { class: 'txn-group__title', text: summary ? 'Selesai. Terima kasih, ' + name : 'Riwayat sesi' }));
        if (!rows.length) {
            box.appendChild(h('p', { class: 'session-hint', text: summary ? 'Tidak ada alat yang dipinjam atau dikembalikan.' : 'Belum ada alat yang diambil atau dikembalikan.' }));
            return;
        }
        const ul = h('ul', { class: 'txn-list' });
        rows.forEach(function (r) { ul.appendChild(logRow(r.it, r.returned)); });
        box.appendChild(ul);
    }

    // ---------- Screens ----------

    function fmtLeft(sec) {
        const s = Math.max(0, Math.ceil(sec || 0));
        return Math.floor(s / 60) + '.' + String(s % 60).padStart(2, '0');
    }

    function showScreen(state) {
        let screen = null;
        document.querySelectorAll('[data-screen]').forEach(function (el) {
            const on = el.getAttribute('data-screen').split(' ').indexOf(state) >= 0;
            el.hidden = !on;
            if (on) {
                screen = el;
                el.querySelectorAll('[data-view]').forEach(function (v) {
                    v.hidden = v.getAttribute('data-view') !== state;
                });
            }
        });
        $('kiosk').setAttribute('data-state', state);
        return screen;
    }

    function renderIdle(s) {
        const box = $('idle-reason');
        if (s.reason && lastState && lastState !== 'idle') reasonShownAt = Date.now();
        const show = s.state === 'idle' && s.reason && REASONS[s.reason] && Date.now() - reasonShownAt < REASON_SHOW_MS;
        box.hidden = !show;
        if (show) box.textContent = REASONS[s.reason];
        if (s.state === 'unknown_card') {
            // A cloned UID: same number as a registered card, other chip.
            // A chip mismatch reads like an unknown card: a cloned UID learns nothing (the admin log keeps it).
            const text = UNKNOWN[s.reason] || ['Kartu belum terdaftar', 'Silakan bertemu Pak Indra untuk mendaftarkan kartu.'];
            $('unknown-title').textContent = text[0];
            $('unknown-sub').textContent = text[1];
            $('unknown-ends').textContent = 'Kembali ke Home dalam ' + Math.ceil(s.unknown_ends_in || 0) + ' detik';
        }
    }

    function renderPerson(s) {
        const st = s.student || {};
        $('ses-name').textContent = st.name || '';
        $('ses-nim').textContent = st.nim || '';
        $('ses-via').textContent = s.via === 'qr' ? 'Sesi QR' : 'Sesi KTM';
    }

    // ---------- QR login (keypad -> emailed QR -> camera) ----------

    let camFailed = false;

    function renderQr(s, entering) {
        const wait = s.state === 'qr_wait';
        if (entering && !wait) {
            $('qr-nim').value = '';
            $('qr-error').textContent = '';
            updateQrSend();
        }
        $('qr-title').textContent = wait ? 'Cek email di HP Anda' : 'Ketik NIM Anda';
        Array.prototype.forEach.call($('qr-steps').children, function (li, i) {
            li.classList.toggle('is-done', wait && i === 0);
            li.classList.toggle('is-active', i === (wait ? 1 : 0));
        });
        if (wait) {
            $('qr-email').textContent = s.qr_email || '';
            $('qr-left').textContent = fmtLeft(s.qr_ends_in);
        }
        const img = $('qr-cam-img');
        if (wait && !camFailed && !img.getAttribute('src')) img.src = '/camera/stream';
        if (!wait) stopCam();
    }

    function stopCam() {
        camFailed = false;
        $('qr-cam-img').removeAttribute('src');   // closes the MJPEG stream
    }

    function updateQrSend() {
        $('qr-send').disabled = $('qr-nim').value.length !== 8;
    }

    async function qrPost(url, body) {
        try {
            return await UI.postJSON(url, body);
        } catch (e) {
            return { success: false, error: 'Tidak dapat menghubungi server.' };
        }
    }

    function initQr() {
        $('qr-open').addEventListener('click', async function () {
            const res = await qrPost('/api/kiosk/qr/open');
            if (!res.success) UI.toast(res.error || 'QR login tidak tersedia', 'danger');
            poll();
        });
        $('qr-cancel').addEventListener('click', async function () {
            await qrPost('/api/kiosk/qr/cancel');
            poll();
        });
        $('qr-form').querySelector('.qr-pad__keys').addEventListener('click', function (e) {
            const key = e.target.closest('[data-key]');
            if (!key) return;
            const k = key.getAttribute('data-key');
            const input = $('qr-nim');
            if (k === 'C') input.value = '';
            else if (k === 'B') input.value = input.value.slice(0, -1);
            else if (input.value.length < 8) input.value += k;
            $('qr-error').textContent = '';
            updateQrSend();
        });
        $('qr-form').addEventListener('submit', async function (e) {
            e.preventDefault();
            const send = $('qr-send');
            if (send.disabled) return;
            send.disabled = true;
            send.textContent = 'Mengirim…';
            const res = await qrPost('/api/kiosk/qr/request', { nim: $('qr-nim').value });
            send.textContent = 'Kirim QR';
            updateQrSend();
            if (!res.success) $('qr-error').textContent = res.error || 'QR belum terkirim.';
            poll();
        });
        $('qr-cam-img').addEventListener('error', function () {
            // No camera (or mock): keep the dark box, do not retry every poll.
            if ($('qr-cam-img').getAttribute('src')) { camFailed = true; $('qr-cam-img').removeAttribute('src'); }
        });
    }

    function render(s) {
        const state = STATES.indexOf(s.state) >= 0 ? s.state : 'idle';
        if (state !== 'summary') summaryExpiredAt = null;
        clearTimeout(summaryExitTimer);
        summaryExitTimer = null;
        showScreen(state);
        if (state === 'session' || state === 'summary') closeDetail();
        const qr = state === 'qr_nim' || state === 'qr_wait';
        if (!qr) stopCam();
        if (qr) {
            closeDetail();
            renderQr(s, lastState !== 'qr_nim' && lastState !== 'qr_wait');
        } else if (state === 'idle' || state === 'unknown_card') {
            renderIdle(s);
        } else {
            renderPerson(s);
            renderLists(s, state === 'summary');
            if (state === 'session') {
                $('ses-left').textContent = fmtLeft(s.expires_in);
                $('btn-cancel').hidden = !s.can_cancel;
            } else {
                $('sum-ends').textContent = 'Kembali ke Home dalam ' + Math.ceil(s.summary_ends_in || 0) + ' detik';
                // The API rounds this value to 0.1 s. Leave the summary at
                // its actual deadline instead of waiting for the next poll.
                const remaining = Math.max(0, Number(s.summary_ends_in) || 0);
                summaryExitTimer = setTimeout(function () {
                    if (lastState !== 'summary') return;
                    summaryExpiredAt = performance.now();
                    showScreen('idle');
                    renderIdle({ state: 'idle', reason: null });
                    lastState = 'idle';
                    poll();
                }, remaining * 1000 + 60);
            }
        }
        lastState = state;

        const alarms = overlayAlarms(s.alarms || [], s.alarm_overlay_seconds);
        const compact = state !== 'idle' && state !== 'unknown_card';
        renderAlarm(alarms, compact);

    }

    // ---------- Alarm ----------

    // The overlay shows an alarm only while it is young and not closed with
    // "Tutup", so the kiosk is usable again; the alarm stays open for admin.
    // While the admin PIN form is open nothing times out under the admin.
    function overlayAlarms(alarms, limitSeconds) {
        if (!$('alarm-admin-form').hidden) {
            return alarms.filter(function (a) { return alarmIds.indexOf(a.alarm_id) !== -1; });
        }
        const limit = limitSeconds > 0 ? limitSeconds : Infinity;
        return alarms.filter(function (a) {
            return !closedAlarms[a.alarm_id] && !(a.age_seconds >= limit);
        });
    }

    function closeAlarmOverlay() {
        alarmIds.forEach(function (id) { closedAlarms[id] = true; });
        closeAdmin();
        renderAlarm([], false);
    }

    function renderAlarm(alarms, compact) {
        const box = $('alarm');
        alarmIds = alarms.map(function (a) { return a.alarm_id; });
        if (!alarms.length) {
            box.hidden = true;
            closeAdmin();
            lastAlarmKey = '';
            document.documentElement.style.setProperty('--alarm-bar-h', '0px');
            return;
        }
        closeDetail();   // the box sits in the top layer, above the alarm
        // A student at the kiosk keeps the screen; the alarm becomes a bottom bar.
        box.classList.toggle('alarm--compact', compact);
        box.hidden = false;
        const key = JSON.stringify(alarms) + Object.keys(toolInfo).length;
        if (key !== lastAlarmKey) {
            lastAlarmKey = key;
            renderAlarmList(alarms);
        }
        document.documentElement.style.setProperty('--alarm-bar-h', compact ? box.offsetHeight + 'px' : '0px');
    }

    function renderAlarmList(alarms) {
        const list = $('alarm-list');
        list.textContent = '';
        $('alarm-count').textContent = alarms.length + ' alat';
        alarms.forEach(function (a) {
            const name = a.tool_name || 'Alat #' + a.tool_id;
            const info = toolInfo[String(a.tool_id)] || {};
            list.appendChild(h('li', { class: 'alarm__item' },
                toolPhoto(info.photo, info.typeName || name, 'lg'),
                h('div', { class: 'txn__text' },
                    h('div', { class: 'txn__name', text: name }),
                    h('div', { class: 'alarm__since', text: 'sejak ' + UI.formatWibTime(a.started_at) }))));
        });
    }

    function openAdmin() {
        $('alarm-admin-btn').hidden = true;
        $('alarm-admin-form').hidden = false;
        $('alarm-error').textContent = '';
        $('alarm-pin').value = '';
        $('alarm-pin').focus();
    }

    function closeAdmin() {
        $('alarm-admin-btn').hidden = false;
        $('alarm-admin-form').hidden = true;
        $('alarm-pin').value = '';
    }

    async function ackAlarms(ev) {
        ev.preventDefault();
        const pin = $('alarm-pin').value;
        if (!pin) return;
        const err = $('alarm-error');
        err.textContent = '';
        try {
            const login = await UI.postJSON('/api/admin/login', { pin: pin });
            if (!login.success) {
                err.textContent = login.error || 'PIN salah';
                $('alarm-pin').select();
                return;
            }
            const ids = alarmIds.slice();
            let failed = 0;
            for (let i = 0; i < ids.length; i++) {
                const res = await UI.postJSON('/api/alarms/' + ids[i] + '/ack');
                if (!res.success) failed += 1;
            }
            // Do not leave the kiosk browser logged in as admin.
            await fetch('/admin/logout', { credentials: 'same-origin', redirect: 'manual' });
            closeAdmin();
            if (failed) UI.toast(failed + ' alarm tidak dapat dimatikan.', 'warn');
            else UI.toast('Alarm dimatikan oleh admin.', 'ok');
            poll();
        } catch (e) {
            err.textContent = 'Tidak dapat menghubungi server.';
        }
    }

    // ---------- Actions ----------

    async function act(url, button) {
        button.disabled = true;
        const label = button.textContent;
        button.textContent = 'Memproses…';
        button.setAttribute('aria-busy', 'true');
        try {
            const res = await UI.postJSON(url);
            if (!res.success) UI.toast(res.error || 'Permintaan gagal', 'danger');
        } catch (e) {
            UI.toast('Tidak dapat menghubungi server.', 'danger');
        } finally {
            button.disabled = false;
            button.textContent = label;
            button.removeAttribute('aria-busy');
            poll();
        }
    }

    // ---------- Poll ----------

    let pollTimer = null;
    let inFlight = false;
    // Opt-in, local-only aggregate diagnostics; never retain state payloads.
    const timingEnabled = new URLSearchParams(window.location.search).get('uhf_timing') === '1';
    const timingSamples = [];
    let previousPollEnd = null;
    if (timingEnabled) {
        window.kioskTiming = function () {
            const result = { samples: timingSamples.length, poll_ms: POLL_MS };
            ['schedule_wait_ms', 'request_ms', 'dom_ms', 'next_frame_ms'].forEach(function (key) {
                const values = timingSamples.map(function (s) { return s[key]; })
                    .filter(function (v) { return Number.isFinite(v); }).sort(function (a, b) { return a - b; });
                result[key] = values.length ? {
                    samples: values.length,
                    mean: values.reduce(function (a, b) { return a + b; }, 0) / values.length,
                    p95: values[Math.ceil(values.length * 0.95) - 1],
                    max: values[values.length - 1],
                } : null;
            });
            result.failures = timingSamples.filter(function (s) { return s.failed; }).length;
            return result;
        };
    }


    // One poll chain; an extra call (after a button) just polls early.
    async function poll() {
        if (inFlight) return;
        clearTimeout(pollTimer);
        inFlight = true;
        const requestStarted = performance.now();
        const started = timingEnabled ? requestStarted : 0;
        const timing = timingEnabled ? {
            schedule_wait_ms: previousPollEnd === null ? null : started - previousPollEnd,
            failed: true,
        } : null;
        try {
            const s = await UI.fetchJSON('/api/kiosk/state');
            if (timing) timing.request_ms = performance.now() - started;
            if (!s.success) throw new Error('State unavailable');
            if (s.success) {
                // A response requested before the local deadline may arrive
                // after it; do not bring an expired summary back on screen.
                if (s.state === 'summary' && summaryExpiredAt !== null && requestStarted <= summaryExpiredAt) return;
                const domStarted = timingEnabled ? performance.now() : 0;
                if (serverDown) serverDown = false;
                experiment = !!s.experiment_mode;
                renderBanners();
                renderBoard(s.board || []);
                render(s);
                if (timing) {
                    timing.failed = false;
                    const domEnd = performance.now();
                    timing.dom_ms = domEnd - domStarted;
                    // Animation-frame boundary is a proxy, not proof of screen paint.
                    requestAnimationFrame(function () { timing.next_frame_ms = performance.now() - domEnd; });
                }
            }
        } catch (e) {
            if (!serverDown) {
                serverDown = true;
                renderBanners();
                if (!lastBoardKey) $('rack-list').querySelector('.empty').textContent = 'Data alat belum tersedia. Menunggu koneksi pulih…';
            }
        } finally {
            if (timing) {
                previousPollEnd = performance.now();
                timingSamples.push(timing);
                if (timingSamples.length > 120) timingSamples.shift();
            }
            inFlight = false;
            pollTimer = setTimeout(poll, POLL_MS);
        }
    }

    // ---------- Init ----------

    document.addEventListener('DOMContentLoaded', function () {
        tickClock();
        setInterval(tickClock, 1000);
        showScreen('idle');
        $('btn-end').addEventListener('click', function () { act('/api/kiosk/end', $('btn-end')); });
        $('btn-cancel').addEventListener('click', function () { act('/api/kiosk/cancel', $('btn-cancel')); });
        $('alarm-close-btn').addEventListener('click', closeAlarmOverlay);
        $('kdetail-close').addEventListener('click', closeDetail);
        $('kdetail').addEventListener('close', function () { detailName = null; });
        $('kdetail').addEventListener('click', function (e) {   // a tap outside the box
            const r = $('kdetail').getBoundingClientRect();
            if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeDetail();
        });
        $('alarm-admin-btn').addEventListener('click', openAdmin);
        $('alarm-admin-close').addEventListener('click', closeAdmin);
        $('alarm-admin-form').addEventListener('submit', ackAlarms);
        initQr();
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') closeAdmin();
        });
        poll();
        pollDevices();
    });
})();
