/*
 * /admin/monitor: tools and loans (search, filters, and a "Kelola" menu per
 * row: warning email, edit unit, edit type, delete unit). A tool taken
 * without a session shows a passive "Diambil tanpa izin" label with its clip;
 * it clears when the tool is read on the rack again. Markers poll every 5 s,
 * tools every second and types every minute/after edits.
 * With several UHF readers the status cell shows each reader's read rate.
 */
(function () {
    'use strict';

    const UI = window.UI;
    const B = window.Board;
    const h = UI.h;
    const CFG = window.ADMIN_MONITOR_CONFIG || {};
    const MARKERS_MS = 5000;
    const LIST_MS = 1000;
    const TYPES_MS = 60000;
    const DAY = 24 * 3600 * 1000;
    const CLOCK = new Intl.DateTimeFormat('id-ID', {
        timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit', hour12: false,
    });

    const $ = function (id) { return document.getElementById(id); };

    let tools = [];
    let readers = null; // {epc: [per reader {rate, age_s} or null]} with several readers
    let types = [];
    let editing = null;
    let markers = {}; // tool_id -> {since, clip_url}
    let markersKey = '';
    let toolsLoaded = false;
    let listsLoading = false;
    let markersLoading = false;
    let typesLoading = false;
    let lastToolsKey = '';

    // ---------- Helpers ----------

    function emptyRow(body, cols, text) {
        body.appendChild(h('tr', null, h('td', { class: 'empty', colspan: String(cols), text: text })));
    }

    // WIB wall clock as a UTC timestamp, so it compares with nowWib().
    function wibMs(value) {
        const t = UI.parseWib(value);
        return t ? Date.UTC(t.y, t.mo - 1, t.d, +t.h, +t.mi) : null;
    }

    function nowWib() {
        return Date.now() + 7 * 3600 * 1000;
    }

    function confirmDialog(title, text, okLabel, danger) {
        const dlg = $('confirm');
        $('confirm-title').textContent = title;
        $('confirm-text').textContent = text;
        const ok = $('confirm-ok');
        ok.textContent = okLabel;
        ok.className = 'btn ' + (danger ? 'btn--danger' : 'btn--primary');
        return new Promise(function (resolve) {
            dlg.addEventListener('close', function onClose() {
                dlg.removeEventListener('close', onClose);
                resolve(dlg.returnValue === 'ok');
            });
            dlg.returnValue = '';
            dlg.showModal();
            ok.focus();
        });
    }

    async function act(button, url, body, okText) {
        button.disabled = true;
        button.setAttribute('aria-busy', 'true');
        try {
            const res = await UI.postJSON(url, body);
            if (res.success) {
                UI.toast(okText, 'ok');
                return true;
            }
            UI.toast(res.error || 'Permintaan gagal', 'danger');
        } catch (e) {
            UI.toast('Tidak dapat menghubungi server.', 'danger');
        } finally {
            button.disabled = false;
            button.removeAttribute('aria-busy');
        }
        return false;
    }

    function personCell(name, nim, photo) {
        const img = photo
            ? h('img', { src: photo, alt: '', loading: 'lazy' })
            : h('span', { class: 'person-cell__blank', 'aria-hidden': 'true' });
        if (photo) img.onerror = function () { img.onerror = null; img.src = CFG.placeholderPhoto; };
        return h('div', { class: 'person-cell' }, img,
            h('div', null, h('span', { text: name || '-' }), nim ? h('span', { class: 'sub', text: nim }) : null));
    }

    // ---------- "Diambil tanpa izin" markers ----------

    async function loadMarkers() {
        if (markersLoading) return;
        markersLoading = true;
        try {
            const res = await UI.fetchJSON('/api/admin/markers');
            if (!res.success) return;
            const key = JSON.stringify(res.markers || []);
            if (key === markersKey) return;
            markersKey = key;
            markers = {};
            (res.markers || []).forEach(function (m) { markers[m.tool_id] = m; });
            if (toolsLoaded) renderTools();
        } catch (e) {
            // Keep the last markers; the tool list reports connection problems.
        } finally { markersLoading = false; }
    }

    // Under the red status: when it left the rack, and the camera clip. Clears by itself on a rack read.
    function markerLabel(m) {
        return h('span', { class: 'marker' },
            h('span', { class: 'marker__text', text: 'Diambil ' + m.since }),
            m.clip_url ? h('a', { class: 'marker__clip', href: m.clip_url, text: 'Lihat klip' }) : null);
    }

    // ---------- Tools and loans ----------

    function toolStatus(t) {
        const kind = B.markOf(t);
        if (markers[t.tool_id]) {
            return h('span', { class: 'legend__item' },
                h('span', { class: 'unit-mark unit-mark--missing', 'aria-hidden': 'true' }),
                h('span', { class: 'status status--danger', text: 'Diambil tanpa izin' }));
        }
        const label = {
            present: ['Di rak', ''],
            borrowed: ['Dipinjam', ''],
            overdue: ['Terlambat', 'status--warn'],
            absent: ['Tidak ada', 'status--warn'],
            missing: ['Diambil tanpa izin', 'status--danger'],
            unknown: ['Belum terbaca', 'status--muted'],
        }[kind];
        return h('span', { class: 'legend__item' },
            h('span', { class: 'unit-mark unit-mark--' + kind, 'aria-hidden': 'true' }),
            h('span', { class: 'status ' + label[1], text: label[0] }));
    }

    function matchesDate(t, range) {
        if (!range) return true;
        const ms = wibMs(t.borrow_time_wib);
        if (ms === null) return false;
        const today = Math.floor(nowWib() / DAY);
        const day = Math.floor(ms / DAY);
        if (range === 'yesterday') return day === today - 1;
        return today - day < +range;
    }

    function readerRates(epc) {
        const any = Object.keys(readers || {})[0];
        const per = (readers && readers[epc]) || (any ? readers[any].map(function () { return null; }) : [null, null]);
        return per.map(function (r, i) {
            return 'R' + (i + 1) + ' ' + (r ? r.rate + '%' : '–');
        }).join(' · ');
    }

    // Rates change every poll; update the text in place so rows and menus stay put.
    function updateReaderRates() {
        document.querySelectorAll('[data-reader-epc]').forEach(function (el) {
            el.textContent = readerRates(el.getAttribute('data-reader-epc'));
        });
    }

    function renderTools() {
        const q = $('loan-search').value.trim().toLowerCase();
        const status = $('loan-status').value;
        const range = $('loan-date').value;
        // Inventory timestamps change every scan, without changing anything shown.
        // Include fields used by button closures as well as visible/filter fields.
        const key = JSON.stringify([q, status, range, range ? Math.floor(nowWib() / DAY) : null, !!readers, markersKey,
            tools.map(function (t) {
                return [t.tool_id, t.type_id, t.name, t.category, t.rfid_uid,
                    t.status, t.presence, t.is_overdue, t.borrower_name, t.borrower_nim,
                    t.borrower_email, t.borrower_photo_url, t.borrow_time_wib, t.due_at];
            }), types.map(function (t) { return [t.type_id, t.name]; })]);
        if (key === lastToolsKey) return;
        lastToolsKey = key;
        const rows = tools.slice().sort(function (a, b) {
            return !!markers[b.tool_id] - !!markers[a.tool_id];  // taken without permission first
        }).filter(function (t) {
            if (status === 'borrowed' && t.status !== 'borrowed') return false;
            if (status === 'overdue' && !t.is_overdue) return false;
            if (range && !matchesDate(t, range)) return false;
            if (!q) return true;
            return [t.name, t.borrower_name, t.borrower_nim].some(function (v) {
                return v && String(v).toLowerCase().indexOf(q) >= 0;
            });
        });
        const borrowed = tools.filter(function (t) { return t.status === 'borrowed'; }).length;
        const overdue = tools.filter(function (t) { return t.is_overdue; }).length;
        const taken = tools.filter(function (t) { return markers[t.tool_id]; }).length;
        $('loans-count').textContent = borrowed + ' dipinjam' + (overdue ? ' · ' + overdue + ' terlambat' : '') +
            (taken ? ' · ' + taken + ' diambil tanpa izin' : '') + ' · ' + tools.length + ' alat';
        const body = $('loans-body');
        body.textContent = '';
        if (!rows.length) {
            emptyRow(body, 6, tools.length ? 'Tidak ada alat yang cocok dengan filter.' : 'Belum ada alat terdaftar.');
            return;
        }
        rows.forEach(function (t) {
            const borrowed = t.status === 'borrowed';
            const type = types.find(function (entry) { return String(entry.type_id) === String(t.type_id); });
            const menu = UI.rowMenu('Kelola', [
                borrowed && t.borrower_email ? {
                    label: 'Kirim pengingat', desc: 'Email ke ' + t.borrower_name,
                    onSelect: function () { sendWarning(t, menu); },
                } : null,
                { label: 'Ubah unit ini', desc: 'Nama dan kategori ' + t.name,
                    onSelect: function () { editTool(t, null); } },
                type ? { label: 'Ubah jenis alat', desc: 'Nama jenis, berlaku untuk semua unit ' + type.name,
                    onSelect: function () { editTool(t, type); } } : null,
                { label: 'Hapus unit', desc: borrowed ? 'Kembalikan dulu sebelum dihapus' : 'Riwayat peminjaman tetap tersimpan',
                    danger: true, separate: true, onSelect: function () { deleteTool(t, menu); } },
            ]);
            body.appendChild(h('tr', markers[t.tool_id] ? { class: 'row--taken' } : null,
                h('td', null, h('button', { type: 'button', class: 'unitlink', text: t.name, onclick: function () { openUnit(t, type); } }),
                    h('span', { class: 'sub num', text: t.rfid_uid || '' }),
                    markers[t.tool_id] ? h('span', { class: 'taken-m' }, markerLabel(markers[t.tool_id])) : null),  // phone row 2
                h('td', null, borrowed ? personCell(t.borrower_name, t.borrower_nim, t.borrower_photo_url) : h('span', { class: 'muted', text: '-' })),
                h('td', { class: 'num' }, borrowed ? UI.wibDateEl(t.borrow_time_wib, true) : null),
                h('td', { class: 'num' + (t.is_overdue ? ' status status--warn' : '') }, borrowed ? UI.wibDateEl(t.due_at, true) : null),
                h('td', null, toolStatus(t), markers[t.tool_id] ? markerLabel(markers[t.tool_id]) : null,
                    readers && t.rfid_uid ? h('span', {
                    class: 'sub num', 'data-reader-epc': t.rfid_uid,
                    title: 'Persentase putaran baca 10 detik terakhir per pembaca',
                }) : null),
                h('td', { class: 'actions' }, menu)));
        });
    }

    // ---------- Unit sheet: state, clip link, details and the last loans/markers ----------

    async function openUnit(t, type) {
        const m = markers[t.tool_id];
        const kind = B.markOf(t);
        $('ud-photo').replaceChildren(B.toolPhoto(t.photo_url, type ? type.name : t.name, 'md'));
        $('ud-title').textContent = t.name;
        $('ud-epc').textContent = t.rfid_uid ? 'EPC ' + t.rfid_uid : '';
        const state = $('ud-state');
        state.className = 'ustate' + (m ? ' ustate--taken' : '');
        state.textContent = '';
        if (m) {
            state.append(h('div', { class: 'ustate__t' }, h('span', { class: 'unit-mark unit-mark--missing', 'aria-hidden': 'true' }), 'Diambil tanpa izin'),
                h('p', { class: 'num', text: 'Sejak ' + m.since + '. Alat keluar dari rak tanpa sesi KTM atau QR.' }),
                h('p', { class: 'muted', text: 'Tanda ini hilang sendiri saat alat terbaca lagi di rak. Tidak ada yang perlu ditutup.' }));
        } else {
            const text = t.status === 'borrowed'
                ? (t.is_overdue ? 'Terlambat. ' : '') + 'Dipinjam ' + t.borrower_name + ', batas ' + UI.formatWibDate(t.due_at, true) + '.'
                : kind === 'present' ? 'Ada di rak.' : kind === 'absent' ? 'Tidak ada di rak.' : 'Belum terbaca di rak.';
            state.append(h('div', { class: 'ustate__t' }, h('span', { class: 'unit-mark unit-mark--' + kind, 'aria-hidden': 'true' }), B.labelOf(kind).replace(/^./, function (c) { return c.toUpperCase(); })),
                h('p', { text: text }));
        }
        const count = tools.filter(function (x) { return String(x.type_id) === String(t.type_id); }).length;
        const dl = $('ud-dl');
        dl.textContent = '';
        const row = function (k, v) { dl.append(h('div', null, h('dt', { text: k }), h('dd', { class: 'num', text: v }))); };
        if (type) row('Jenis', type.name + ' (' + count + ' unit)');
        row('Peminjam', t.status === 'borrowed' ? t.borrower_name : (m ? 'Tanpa sesi' : '-'));
        if (readers && t.rfid_uid) row('Pembaca', readerRates(t.rfid_uid));
        $('ud-clip').hidden = !(m && m.clip_url);
        if (m && m.clip_url) $('ud-clip').href = m.clip_url;
        const hist = $('ud-hist');
        hist.replaceChildren(h('li', null, h('span'), h('span', { text: 'Memuat…' })));
        $('unit-sheet').showModal();
        try {
            const res = await UI.fetchJSON('/api/admin/tool_units/' + t.tool_id + '/history');
            if (!res.success) throw new Error(res.error);
            hist.textContent = '';
            (res.history || []).forEach(function (e) {
                const what = e.kind === 'taken'
                    ? h('span', { class: 'is-taken', text: 'Diambil tanpa izin' })
                    : h('span', { text: 'Dipinjam ' + e.student_name + (e.ended_at ? ', kembali ' + UI.formatWibTime(e.ended_at) : ', belum kembali') });
                hist.append(h('li', null, h('span', { class: 'num', text: UI.formatWibDate(e.at, true) }), what));
            });
            if (!hist.children.length) hist.append(h('li', null, h('span'), h('span', { class: 'muted', text: 'Belum ada riwayat.' })));
        } catch (e) {
            hist.replaceChildren(h('li', null, h('span'), h('span', { class: 'muted', text: 'Riwayat belum dapat dimuat.' })));
        }
    }
    $('ud-close').addEventListener('click', function () { $('unit-sheet').close(); });
    $('unit-sheet').addEventListener('click', function (e) { if (e.target === e.currentTarget) e.currentTarget.close(); });  // backdrop tap

    async function deleteTool(t, button) {
        if (t.status === 'borrowed') {
            UI.toast(t.name + ' masih dipinjam ' + t.borrower_name + '; kembalikan dulu sebelum dihapus.', 'warn');
            return;
        }
        const ok = await confirmDialog('Hapus ' + t.name + '?',
            'Unit ini hilang dari Home dan daftar alat, dan tag RFID-nya bisa dipakai untuk unit baru. ' +
            'Riwayat peminjamannya tetap tersimpan.', 'Hapus unit', true);
        if (!ok) return;
        if (await act(button, '/api/admin/tool_units/' + t.tool_id + '/delete', {}, t.name + ' dihapus.')) {
            loadLists();
            loadTypes();
        }
    }

    async function sendWarning(t, button) {
        const ok = await confirmDialog('Kirim pengingat?',
            'Email pengingat pengembalian ' + t.name + ' dikirim ke ' + t.borrower_name + ' (' + t.borrower_email + ').',
            'Kirim email', false);
        if (!ok) return;
        const original = button.textContent;
        button.textContent = 'Mengirim…';
        await act(button, '/api/admin/send_warning_email', {
            student_name: t.borrower_name,
            student_email: t.borrower_email,
            tool_name: t.name,
            borrow_date: t.borrow_time_wib || '',
        }, 'Email pengingat terkirim ke ' + t.borrower_name + '.');
        button.textContent = original;
    }

    // ---------- Tool editing ----------

    function editTool(tool, type) {
        editing = { tool: tool, type: type };
        $('edit-title').textContent = type ? 'Ubah jenis alat' : 'Ubah unit';
        $('edit-name').value = type ? type.name : tool.name;
        $('edit-category').value = tool.category || '';
        $('edit-category-field').hidden = !!type;
        $('edit-category').required = !type;
        $('edit-hint').textContent = type
            ? 'Nama baru berlaku untuk semua unit dalam jenis ini.'
            : 'EPC, status rak, dan status peminjaman tetap dikelola sistem.';
        $('edit-tool').showModal();
        $('edit-name').focus();
    }

    $('edit-cancel').addEventListener('click', function () { $('edit-tool').close(); });
    $('edit-form').addEventListener('submit', async function (event) {
        event.preventDefault();
        const current = editing;
        const url = current.type
            ? '/api/admin/tool_types/' + current.type.type_id + '/edit'
            : '/api/admin/tool_units/' + current.tool.tool_id + '/edit';
        if (await act($('edit-save'), url, {
            name: $('edit-name').value.trim(), category: $('edit-category').value.trim(),
        }, 'Data alat diperbarui.')) {
            $('edit-tool').close();
            loadLists();
            loadTypes();
        }
    });

    // ---------- Load ----------

    async function loadTypes() {
        if (typesLoading) return;
        typesLoading = true;
        try {
            const result = await UI.fetchJSON('/api/admin/tool_types');
            if (!result.success) return;
            types = result.tool_types || [];
            if (toolsLoaded) renderTools();
        } catch (e) {
            // Keep the last type metadata; live tool status loads independently.
        } finally { typesLoading = false; }
    }

    async function loadLists() {
        if (listsLoading) return;
        listsLoading = true;
        try {
            const res = await UI.fetchJSON('/api/admin/tools_status');
            if (res.error === 'Unauthorized') {
                window.location.href = '/admin/login';
                return;
            }
            if (!res.success) throw new Error('Lists unavailable');
            UI.loadNotice('tools-error', '');
            toolsLoaded = true;
            tools = res.tools || [];
            readers = res.readers || null;
            renderTools();
            updateReaderRates();
            const at = CLOCK.format(new Date()).replace(':', '.');
            $('updated').textContent = 'Diperbarui ' + at;
            $('ptop-sub').textContent = tools.length + ' unit · diperbarui ' + at;  // phone title bar subtitle
        } catch (e) {
            UI.loadNotice('tools-error', 'Daftar alat belum dapat diperbarui. Data terakhir tetap ditampilkan; mencoba kembali otomatis.', loadLists);
            if (!toolsLoaded) {
                $('loans-body').textContent = '';
                emptyRow($('loans-body'), 6, 'Data alat belum tersedia. Coba muat kembali.');
            }
        } finally { listsLoading = false; }
    }

    $('loan-search').addEventListener('input', renderTools);
    $('loan-status').addEventListener('change', renderTools);
    $('loan-date').addEventListener('change', renderTools);

    loadMarkers();
    loadLists();
    loadTypes();
    setInterval(loadMarkers, MARKERS_MS);
    setInterval(loadLists, LIST_MS);
    setInterval(loadTypes, TYPES_MS);
})();
