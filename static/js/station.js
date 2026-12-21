/*
 * Station screen: polls /api/station/state and shows one
 * screen per state (idle / unknown_card, qr_login / qr_expired /
 * phone_unlinked, session / summary), plus the client-side guide and the
 * passive "diambil tanpa izin" notice. The logic runs server-side; this page
 * only shows it and sends "Selesai" / "Bukan saya" and the QR login open/cancel.
 */
(function () {
    'use strict';

    const UI = window.UI;
    const h = UI.h;

    const POLL_MS = 500;
    const DEVICE_POLL_MS = 5000;
    const REASON_SHOW_MS = 8000;
    const STATES = ['idle', 'unknown_card', 'qr_login', 'qr_expired', 'phone_unlinked', 'session', 'summary'];
    const QR_STATES = ['qr_login', 'qr_expired', 'phone_unlinked'];
    const QR_ROTATE_S = 30;
    const NOTICE_S = 4;        // qr_expired / phone_unlinked, then the backend returns to qr_login
    const GUIDE_S = 60;
    const TANPA_IZIN_S = 10;   // how long the passive notice stays

    // unknown_card reasons with their own title and line.
    const UNKNOWN = {
        experiment: ['Peminjaman ditutup sementara', 'Rak sedang dipakai untuk pengukuran. Silakan bertemu Pak Indra.'],
        not_registered: ['NIM belum terdaftar', 'Silakan hubungi Pak Indra untuk mendaftar.'],
    };

    const REASONS = {
        cancelled: 'Sesi dibatalkan. Tidak ada alat yang tercatat.',
    };

    // Unit mark kinds, in legend order.
    const MARKS = [
        ['present', 'di rak'],
        ['borrowed', 'dipinjam'],
        ['overdue', 'terlambat'],
        ['missing', 'diambil tanpa izin'],
        ['absent', 'tidak ada'],
        ['unknown', 'belum terbaca'],
    ];

    const $ = function (id) { return document.getElementById(id); };

    let lastState = null;
    let alarmed = {}; // tool_id -> true for units with an open alarm
    let lastBoardKey = '';
    let lastListsKey = '';
    let reasonShownAt = 0;
    let summaryExitTimer = null;
    let summaryExpiredAt = null;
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

    const dateFmt = new Intl.DateTimeFormat('id-ID', {
        timeZone: 'Asia/Jakarta', weekday: 'long', day: 'numeric', month: 'long',
    });

    function tickClock() {
        const text = timeFmt.format(new Date()).replace(':', '.');
        document.querySelectorAll('[data-clock]').forEach(function (el) {
            if (el.textContent !== text) el.textContent = text;
        });
        const day = dateFmt.format(new Date());
        document.querySelectorAll('[data-date]').forEach(function (el) {
            if (el.textContent !== day) el.textContent = day;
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
        try {
            renderBanners();
        } finally {
            setTimeout(pollDevices, DEVICE_POLL_MS);
        }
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
            if (u.presence === 'missing') return alarmed[String(u.tool_id)] ? 'missing' : 'absent';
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
            text += ' · ' + g.missing + ' tanpa izin';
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
        if (kind === 'missing') return ['Diambil tanpa izin', ' status--danger', 'Tidak terbaca di rak'];
        if (kind === 'absent') return ['Tidak ada', ' status--warn', 'Tidak terbaca di rak'];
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

    function renderBoard(board, alarms) {
        const key = JSON.stringify([board, alarms]);
        if (key === lastBoardKey) return;
        lastBoardKey = key;
        alarmed = {};
        (alarms || []).forEach(function (a) { alarmed[String(a.tool_id)] = true; });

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

    // ---------- What was borrowed (no return rows: returning needs no UI) ----------

    function logRow(it) {
        const info = toolInfo[String(it.tool_id)] || {};
        const meta = h('div', { class: 'txn__meta' }, 'Kembalikan paling lambat ');
        if (it.due_at) meta.appendChild(h('span', { class: 'txn__due', text: UI.formatWibDay(it.due_at) }));
        return h('li', { class: 'txn' },
            toolPhoto(info.photo, info.typeName || it.tool_name, 'lg'),
            h('div', { class: 'txn__text' },
                h('div', { class: 'txn__name', text: it.tool_name }),
                it.due_at ? meta : null),
            h('span', { class: 'txn__time num', text: it.at ? UI.formatWibTime(it.at) : '' }));
    }

    function renderLists(s, summary) {
        const borrowed = (s.borrowed || []).slice()
            .sort(function (a, b) { return String(b.at || '').localeCompare(String(a.at || '')); });
        const name = (s.student && s.student.name) || '';
        const key = JSON.stringify([summary, name, borrowed, Object.keys(toolInfo).length]);
        if (key === lastListsKey) return;
        lastListsKey = key;

        const box = summary ? $('sum-list') : $('ses-scroll');
        box.textContent = '';
        if (summary) $('sum-title').textContent = 'Selesai. Terima kasih, ' + (name.split(/\s+/)[0] || '') + '.';
        else $('ses-count').textContent = borrowed.length ? borrowed.length + ' alat' : '';
        if (!borrowed.length) {
            box.appendChild(h('p', { class: 'ses-empty', text: summary ? 'Tidak ada alat yang dipinjam.' : 'Belum ada alat yang diambil.' }));
        } else {
            const ul = h('ul', { class: 'txn-list' });
            borrowed.forEach(function (it) { ul.appendChild(logRow(it)); });
            box.appendChild(ul);
        }
        if (!summary) updateScrollHint();
    }

    // Fade + "Geser" hint only while more rows hide below the fold of the fixed-height box.
    function updateScrollHint() {
        const box = $('ses-scroll');
        const more = box.scrollHeight > box.clientHeight + 4 && box.scrollTop + box.clientHeight < box.scrollHeight - 4;
        box.classList.toggle('is-more', more);
        $('ses-more').hidden = !more;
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
                    v.hidden = v.getAttribute('data-view').split(' ').indexOf(state) < 0;
                });
            }
        });
        $('station').setAttribute('data-state', state);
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
        const phone = s.via === 'passkey' || s.via === 'qr';
        $('ses-via-text').textContent = phone ? 'Sesi HP' : 'Sesi KTM';
        $('ses-via').querySelectorAll('[data-via]').forEach(function (el) {
            el.hidden = el.getAttribute('data-via') !== (phone ? 'passkey' : 'ktm');
        });
    }

    // ---------- Guide (Cara pakai): client side only, auto-closes ----------

    let guideEndsAt = 0;

    function openGuide() {
        guideEndsAt = Date.now() + GUIDE_S * 1000;
        closeDetail();
        render(lastS || { state: 'idle' });
    }

    function closeGuide() {
        guideEndsAt = 0;
        render(lastS || { state: 'idle' });
    }

    // ---------- QR login (phone scans a rotating QR, then confirms with a passkey) ----------

    let qrEndsAt = 0;        // performance.now() when the shown QR stops being valid
    let qrLoading = false;
    let qrHasImage = false;

    async function fetchQr(fresh) {
        if (qrLoading) return;
        qrLoading = true;
        try {
            const res = await UI.fetchJSON('/api/station/qr');
            if (!res || !res.qr) throw new Error('no qr');
            const img = $('qr-img');
            img.src = res.qr;
            img.hidden = false;
            qrHasImage = true;
            qrEndsAt = performance.now() + (Number(res.expires_in) || QR_ROTATE_S) * 1000;
            $('qr-new').hidden = !fresh;
            $('qr-frame').classList.remove('is-new');
            if (fresh) { void $('qr-frame').offsetWidth; $('qr-frame').classList.add('is-new'); }
        } catch (e) {
            qrEndsAt = performance.now() + 2000;   // try again shortly
        } finally {
            qrLoading = false;
        }
    }

    function tickQr() {
        if (QR_STATES.indexOf(lastState) < 0) return;
        const left = (qrEndsAt - performance.now()) / 1000;
        $('qr-bar').style.transform = 'scaleX(' + Math.max(0, Math.min(1, left / QR_ROTATE_S)).toFixed(3) + ')';
        if (left <= 0) fetchQr(false);
    }

    function leaveQr() {
        qrHasImage = false;
        qrEndsAt = 0;
        $('qr-img').hidden = true;
        $('qr-img').removeAttribute('src');
        $('qr-new').hidden = true;
    }

    function renderQr(s, prev) {
        if (QR_STATES.indexOf(prev) < 0) { leaveQr(); fetchQr(false); }
        else if (s.state === 'qr_expired' && prev !== 'qr_expired') fetchQr(true);
        else if (s.state === 'qr_login' && !qrHasImage) fetchQr(false);
        if (s.state === 'qr_login' && prev !== 'qr_login') $('qr-new').hidden = true;
        if (s.state !== 'qr_login') {
            const left = Math.max(0, Number(s.notice_ends_in) || 0);
            document.querySelectorAll('[data-notice-left]').forEach(function (el) { el.textContent = Math.ceil(left); });
            document.querySelectorAll('.refuse__back .qr-timer__bar span').forEach(function (el) {
                el.style.transform = 'scaleX(' + Math.min(1, left / NOTICE_S).toFixed(3) + ')';
            });
        }
    }

    function initQr() {
        $('qr-open').addEventListener('click', async function () {
            try {
                const res = await UI.postJSON('/api/station/qr/open');
                if (!res.success) UI.toast(res.error || 'QR login tidak tersedia', 'danger');
            } catch (e) {
                UI.toast('Tidak dapat menghubungi server.', 'danger');
            }
            poll();
        });
        $('qr-cancel').addEventListener('click', async function () {
            try { await UI.postJSON('/api/station/qr/cancel'); } catch (e) { /* the poll shows the truth */ }
            poll();
        });
        setInterval(tickQr, 250);
    }

    // ---------- Render ----------

    let lastS = null;

    function render(s) {
        lastS = s;
        let state = STATES.indexOf(s.state) >= 0 ? s.state : 'idle';
        if (state !== 'summary') summaryExpiredAt = null;
        clearTimeout(summaryExitTimer);
        summaryExitTimer = null;
        const home = state === 'idle' || state === 'unknown_card';
        // The guide is a Home overlay: any other state (a card, a QR) ends it.
        if (!home || (guideEndsAt && Date.now() >= guideEndsAt)) guideEndsAt = 0;
        const guide = guideEndsAt > 0;
        if (!home) closeStaticQrPopups();   // a card or QR login takes over the screen
        showScreen(guide ? 'guide' : state);
        if (guide) {
            $('guide-left').textContent = Math.ceil((guideEndsAt - Date.now()) / 1000) + ' detik';
        } else if (state === 'session' || state === 'summary') {
            closeDetail();
        }
        const prev = lastState;
        if (QR_STATES.indexOf(state) >= 0) {
            closeDetail();
            renderQr(s, prev);
        } else if (QR_STATES.indexOf(prev) >= 0) {
            leaveQr();
        }
        if (home) {
            renderIdle(s);
        } else if (state === 'session' || state === 'summary') {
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
        renderNotice(home && !guide ? (s.alarms || []) : []);
    }

    // ---------- "Diambil tanpa izin": passive notice over the Home rack, hides itself ----------

    let noticeKey = '';

    function renderNotice(alarms) {
        const box = $('notice-izin');
        const young = alarms.filter(function (a) { return !(a.age_seconds >= TANPA_IZIN_S); });
        if (!young.length) { box.hidden = true; noticeKey = ''; return; }
        // Newest first; one line names the newest tool, "dan N lainnya" for the rest.
        young.sort(function (a, b) { return String(b.started_at || '').localeCompare(String(a.started_at || '')); });
        const a = young[0];
        const key = JSON.stringify([a.alarm_id, young.length, Object.keys(toolInfo).length]);
        if (key !== noticeKey) {
            noticeKey = key;
            const name = a.tool_name || 'Alat #' + a.tool_id;
            const info = toolInfo[String(a.tool_id)] || {};
            const photo = $('notice-photo');
            photo.textContent = '';
            photo.appendChild(toolPhoto(info.photo, info.typeName || name, 'sm'));
            const tool = $('notice-tool');
            tool.textContent = name;
            tool.appendChild(h('span', { class: 'num notice-izin__time', text: ' · ' + UI.formatWibTime(a.started_at) }));
            if (young.length > 1) tool.appendChild(document.createTextNode(' dan ' + (young.length - 1) + ' lainnya'));
            // The bar drains over the notice life; negative delay = already aged.
            const bar = $('notice-timer');
            const age = Math.max(0, Number(a.age_seconds) || 0);
            bar.style.animationDelay = '-' + age + 's';
            bar.style.transform = 'scaleX(' + Math.max(0, 1 - age / TANPA_IZIN_S).toFixed(3) + ')';
            box.hidden = true;   // restart the enter animation for a new alarm
            void box.offsetWidth;
        }
        box.hidden = false;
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
        window.stationTiming = function () {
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
            const s = await UI.fetchJSON('/api/station/state');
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
                renderBoard(s.board || [], s.alarms || []);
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

    // ---------- Static QR popups ----------

    const STATIC_QR_POP_MS = 120000;
    const staticQrClosers = [];

    function closeStaticQrPopups() {
        staticQrClosers.forEach(function (close) { close(); });
    }

    function initStaticQrPopup(name) {
        const dlg = $(name + '-pop');
        if (!dlg) return;
        let timer;
        function close() {
            clearTimeout(timer);
            if (dlg.open) dlg.close();
        }
        staticQrClosers.push(close);
        $(name + '-open').addEventListener('click', function () {
            if (dlg.open) return;
            dlg.showModal();
            clearTimeout(timer);
            timer = setTimeout(close, STATIC_QR_POP_MS);
        });
        $(name + '-close').addEventListener('click', close);
        dlg.addEventListener('close', function () { if (!dlg.open) clearTimeout(timer); });
        dlg.addEventListener('click', function (e) {   // a tap outside the box
            const r = dlg.getBoundingClientRect();
            if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) close();
        });
    }

    // ---------- Hidden photobooth entry: 5 quick taps on the reader tab ----------

    const BOOTH_TAPS = 5;
    const BOOTH_TAP_MS = 2500;   // all taps within this window

    function initBoothTaps() {
        const cue = $('reader-cue');
        if (!cue) return;
        let taps = [];
        cue.addEventListener('pointerdown', function () {
            const now = Date.now();
            taps = taps.filter(function (t) { return now - t < BOOTH_TAP_MS; });
            taps.push(now);
            if (taps.length < BOOTH_TAPS) return;
            taps = [];
            window.location.href = '/photobooth';   // the layout picker first
        });
    }

    // ---------- Init ----------

    document.addEventListener('DOMContentLoaded', function () {
        tickClock();
        setInterval(tickClock, 1000);
        showScreen('idle');
        $('btn-end').addEventListener('click', function () { act('/api/station/end', $('btn-end')); });
        $('btn-cancel').addEventListener('click', function () { act('/api/station/cancel', $('btn-cancel')); });
        $('guide-open').addEventListener('click', openGuide);
        $('guide-close').addEventListener('click', closeGuide);
        $('ses-scroll').addEventListener('scroll', updateScrollHint, { passive: true });
        $('kdetail-close').addEventListener('click', closeDetail);
        $('kdetail').addEventListener('close', function () { detailName = null; });
        $('kdetail').addEventListener('click', function (e) {   // a tap outside the box
            const r = $('kdetail').getBoundingClientRect();
            if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeDetail();
        });
        initBoothTaps();
        initStaticQrPopup('form');
        initStaticQrPopup('guidebook');
        initQr();
        poll();
        pollDevices();
    });
})();
