/* Peminjam list (canvas page 5): HP and Kartu state, loans, and a "Kelola"
 * menu per borrower (hubungkan (ulang) HP, lepas HP, daftarkan / lepas kartu,
 * reset sidik chip, confirmed reminder emails, delete with history kept).
 * A borrower without a linked phone or a card is "Belum lengkap". */
(function () {
    'use strict';
    const UI = window.UI;
    const h = UI.h;
    const CFG = window.ADMIN_STUDENTS_CONFIG;
    const $ = function (id) { return document.getElementById(id); };
    const clock = new Intl.DateTimeFormat('id-ID', {
        timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit', hour12: false,
    });
    let students = [];
    let tools = [];
    let loaded = false;
    let loading = false;

    function loansFor(student) {
        return tools.filter(function (t) { return t.status === 'borrowed' && t.borrower_nim === student.nim; });
    }

    const NON = !!CFG.nonTab;  // tab Non-mahasiswa: rows with a category, no Daftar NIM
    const NOUN = NON ? 'peminjam' : 'mahasiswa';

    function person(student) {
        const img = student.photo_url
            ? h('img', { src: student.photo_url, alt: '', loading: 'lazy' })
            : h('span', { class: 'person-cell__blank', 'aria-hidden': 'true' });
        if (student.photo_url) img.onerror = function () { img.onerror = null; img.src = CFG.placeholderPhoto; };
        return h('div', { class: 'person-cell' }, img, h('div', null,
            h('strong', { text: student.name }), NON
                ? h('span', { class: 'sub' }, h('span', { class: 'nm-tag', text: student.category }), student.unit || '')
                : h('span', { class: 'sub num', text: student.nim })));
    }

    function confirmation(text, title, okLabel, danger) {
        const dialog = $('reminder');
        $('reminder-title').textContent = title || 'Kirim pengingat?';
        $('reminder-text').textContent = text;
        $('reminder-ok').textContent = okLabel || 'Kirim email';
        $('reminder-ok').className = 'btn ' + (danger ? 'btn--danger' : 'btn--primary');
        return new Promise(function (resolve) {
            dialog.addEventListener('close', function close() {
                dialog.removeEventListener('close', close);
                resolve(dialog.returnValue === 'ok');
            });
            dialog.returnValue = '';
            dialog.showModal();
        });
    }

    async function remind(student, loan, button) {
        const ok = await confirmation('Kirim pengingat pengembalian ' + loan.name + ' ke ' + student.name + ' (' + student.email + ')?');
        if (!ok) return;
        button.disabled = true;
        try {
            const result = await UI.postJSON('/api/admin/send_warning_email', {
                student_name: student.name, student_email: student.email,
                tool_name: loan.name, borrow_date: loan.borrow_time_wib || '',
            });
            UI.toast(result.success ? 'Email pengingat terkirim.' : result.error || 'Pengiriman gagal.', result.success ? 'ok' : 'danger');
        } catch (error) {
            UI.toast('Tidak dapat menghubungi server.', 'danger');
        } finally {
            button.disabled = false;
        }
    }

    async function removeStudent(student, loans, button) {
        if (loans.length) {
            UI.toast(student.name + ' masih meminjam ' + loans.map(function (l) { return l.name; }).join(', ') +
                '; kembalikan dulu sebelum dihapus.', 'warn');
            return;
        }
        const ok = await confirmation(student.name + ' (' + student.nim + ') hilang dari daftar, kartu dan fotonya dilepas. ' +
            'Riwayat peminjamannya tetap tersimpan.' + (NON ? '' : ' Kalau mendaftar lagi dengan NIM yang sama, datanya dipulihkan.'),
            'Hapus ' + NOUN + '?', 'Hapus ' + NOUN, true);
        if (!ok) return;
        button.disabled = true;
        try {
            const result = await UI.postJSON('/api/admin/students/' + encodeURIComponent(student.student_id) + '/delete', {});
            UI.toast(result.success ? student.name + ' dihapus.' : result.error || 'Penghapusan gagal.', result.success ? 'ok' : 'danger');
            if (result.success) load();
        } catch (error) {
            UI.toast('Tidak dapat menghubungi server.', 'danger');
        } finally {
            button.disabled = false;
        }
    }

    async function resetProfile(student, button) {
        const ok = await confirmation('Sidik chip kartu ' + student.name + ' dihapus. Tempelan berikutnya di station menyimpannya lagi, ' +
            'jadi pastikan yang menempel nanti adalah ' + student.name + ' dengan kartu aslinya.',
            'Reset sidik chip?', 'Reset sidik chip', true);
        if (!ok) return;
        button.disabled = true;
        try {
            const result = await UI.postJSON('/api/admin/students/' + encodeURIComponent(student.student_id) + '/nfc/reset', {});
            UI.toast(result.success ? 'Sidik chip direset; minta ' + student.name + ' menempel kartu di station.' : result.error || 'Reset gagal.', result.success ? 'ok' : 'danger');
            if (result.success) load();
        } catch (error) {
            UI.toast('Tidak dapat menghubungi server.', 'danger');
        } finally {
            button.disabled = false;
        }
    }

    const PHONE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="2.5" width="12" height="19" rx="2"></rect><path d="M10 18.5h4"></path></svg>';
    const CARD_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="18" height="12" rx="1"></rect><path d="M7 11h5"></path></svg>';
    function mark(ok, icon, yes, no) {
        const el = h('span', { class: 'mark' + (ok ? '' : ' status--warn') });
        el.innerHTML = icon;  // constant markup
        el.appendChild(document.createTextNode(ok ? yes : no));
        return h('td', null, el);
    }
    function incomplete(s) { return !s.phone_linked || !s.has_nfc; }
    function tail(s) { return s.card_tail ? '•• •• ' + s.card_tail.slice(0, 2) + ' ' + s.card_tail.slice(2) : ''; }

    async function simplePost(url, okText, button) {
        button.disabled = true;
        try {
            const result = await UI.postJSON(url, {});
            const ok = result.success || result.ok;
            UI.toast(ok ? okText : result.error || 'Gagal.', ok ? 'ok' : 'danger');
            if (ok) load();
        } catch (error) {
            UI.toast('Tidak dapat menghubungi server.', 'danger');
        } finally {
            button.disabled = false;
        }
    }

    async function linkPhone(student) {
        const token = await window.PhoneLink.open({ student_id: student.student_id }, student);
        if (token) { UI.toast('HP ' + student.name + ' terhubung.', 'ok'); load(); }
    }

    async function unlinkPhone(student, button) {
        const f = window.PhoneLink.firstName(student.name);
        const ok = await confirmation('Passkey dicabut. ' + f + ' tidak bisa pinjam lewat HP sampai dihubungkan lagi.',
            'Lepas HP ' + student.name + '?', 'Lepas HP', true);
        if (ok) simplePost('/api/admin/students/' + encodeURIComponent(student.student_id) + '/phone/revoke', 'HP ' + student.name + ' dilepas.', button);
    }

    async function releaseCard(student, button) {
        const f = window.PhoneLink.firstName(student.name);
        const ok = await confirmation('Kartu ' + tail(student) + ' bisa didaftarkan lagi ke siapa saja. ' + f +
            ' ditandai Belum lengkap sampai kartu baru didaftarkan. Riwayat peminjaman tetap tersimpan.',
            'Lepas kartu ' + student.name + '?', 'Lepas kartu', true);
        if (ok) simplePost('/api/admin/students/' + encodeURIComponent(student.student_id) + '/nfc/release', 'Kartu ' + student.name + ' dilepas.', button);
    }

    function render() {
        const query = $('student-search').value.trim().toLowerCase();
        const filter = $('student-filter').value;
        const mine = students.filter(function (s) { return NON ? !!s.category : !s.category; });
        const rows = mine.filter(function (student) {
            const loans = loansFor(student);
            if (['Dosen', 'Tendik', 'Lain-lain'].indexOf(filter) >= 0 && student.category !== filter) return false;
            if (filter === 'borrowed' && !loans.length) return false;
            if (filter === 'overdue' && !loans.some(function (t) { return t.is_overdue; })) return false;
            if (filter === 'incomplete' && !incomplete(student)) return false;
            return !query || [student.name, student.nim, student.email, student.phone, student.unit].some(function (value) {
                return value && value.toLowerCase().indexOf(query) >= 0;
            });
        });
        $('students-count').textContent = mine.length + (NON ? ' orang' : ' mahasiswa') + ' · ' +
            mine.filter(incomplete).length + ' belum lengkap';
        const body = $('students-body');
        body.textContent = '';
        if (!rows.length) {
            body.appendChild(h('tr', null, h('td', { colspan: '5', class: 'empty', text: mine.length ? 'Tidak ada ' + NOUN + ' yang cocok dengan pencarian atau filter.' : 'Belum ada ' + NOUN + ' terdaftar.' })));
        }
        rows.forEach(function (student) {
            const loans = loansFor(student);
            const details = h('td');
            if (!loans.length) details.appendChild(h('span', { class: 'muted', text: 'Tidak ada pinjaman aktif' }));
            loans.forEach(function (loan) {
                details.appendChild(h('div', null, h('strong', { text: loan.name }),
                    h('span', { class: 'sub' + (loan.is_overdue ? ' status--warn' : ''),
                        text: (loan.is_overdue ? 'Terlambat · ' : 'Batas: ') + UI.formatWibDate(loan.due_at, true) })));
            });
            const f = window.PhoneLink.firstName(student.name);
            const items = [];
            if (student.phone_linked) {
                items.push({ label: 'Hubungkan ulang HP', desc: f + ' membuat passkey baru di HP barunya. Passkey lama dicabut.',
                    onSelect: function () { linkPhone(student); } });
                items.push({ label: 'Lepas HP', desc: 'Passkey dicabut. ' + f + ' tidak bisa pinjam lewat HP sampai dihubungkan lagi',
                    onSelect: function () { unlinkPhone(student, menu); } });
            } else {
                items.push({ label: 'Hubungkan HP', desc: 'Minta ' + f + ' men-scan QR dengan kamera HP-nya',
                    onSelect: function () { linkPhone(student); } });
            }
            if (student.has_nfc) {
                items.push({ label: 'Lepas kartu', desc: 'Kartu ' + tail(student) + ' bisa didaftarkan lagi ke siapa saja',
                    onSelect: function () { releaseCard(student, menu); } });
            } else {
                items.push({ label: 'Daftarkan kartu', desc: 'Baca kartu ' + f + ' di station atau dengan HP admin',
                    onSelect: function () {
                        window.location.href = CFG.registerUrl + '?student_id=' + encodeURIComponent(student.student_id);
                    } });
            }
            if (student.has_nfc && student.nfc_profile_complete) items.push({ label: 'Reset sidik chip',
                desc: 'Station menyimpan ulang chip pada tempelan berikutnya',
                onSelect: function () { resetProfile(student, menu); } });
            if (student.email) loans.forEach(function (loan) {
                items.push({ label: 'Kirim pengingat', desc: loan.name + ' · ke ' + student.email,
                    onSelect: function () { remind(student, loan, menu); } });
            });
            items.push({ label: 'Hapus ' + NOUN, danger: true, separate: true,
                desc: loans.length ? 'Kembalikan semua pinjaman dulu' : 'Riwayat peminjaman tetap tersimpan',
                onSelect: function () { removeStudent(student, loans, menu); } });
            const menu = UI.rowMenu('Kelola', items);
            const actions = h('td', { class: 'actions' }, menu);
            body.appendChild(h('tr', null, h('td', null, person(student)),
                mark(student.phone_linked, PHONE_ICON, 'Terhubung', 'Belum terhubung'),
                mark(student.has_nfc, CARD_ICON, 'Terdaftar', 'Belum ada'),
                details, actions));
        });
    }

    async function load() {
        if (loading) return;
        loading = true;
        try {
            const results = await Promise.all([UI.fetchJSON('/api/admin/students'), UI.fetchJSON('/api/admin/tools_status')]);
            if (results.some(function (r) { return r.error === 'Unauthorized'; })) {
                window.location.href = '/admin/login';
                return;
            }
            if (!results.every(function (r) { return r.success; })) {
                throw new Error('Students unavailable');
            }
            UI.loadNotice('students-error', '');
            loaded = true;
            students = results[0].students || [];
            tools = results[1].tools || [];
            render();
            $('updated').textContent = 'Diperbarui ' + clock.format(new Date()).replace(':', '.');
        } catch (error) {
            UI.loadNotice('students-error', 'Data mahasiswa belum dapat diperbarui. Data terakhir tetap ditampilkan; mencoba kembali otomatis.', load);
            if (!loaded) $('students-body').querySelector('.empty').textContent = 'Data mahasiswa belum tersedia. Coba muat kembali.';
        } finally { loading = false; }
    }
    // ---------- Daftar NIM: stats and upload (adds or renames, never deletes) ----------

    const rosterDialog = $('roster-dialog');
    if (rosterDialog) {
        $('roster-open').addEventListener('click', function () { loadRoster(); rosterDialog.showModal(); });
        $('roster-close').addEventListener('click', function () { rosterDialog.close(); });
        // A tap on the backdrop closes it (backdrop clicks land on the dialog, outside its box).
        rosterDialog.addEventListener('click', function (e) {
            const r = rosterDialog.getBoundingClientRect();
            if (e.target === rosterDialog && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) rosterDialog.close();
        });
    }

    async function loadRoster() {
        try {
            const r = await UI.fetchJSON('/api/admin/roster');
            if (!r.success) return;
            showRoster(r);
        } catch (e) { /* the next upload or reload shows it */ }
    }
    function showRoster(r) {
        $('roster-total').textContent = r.total;
        $('roster-registered').textContent = r.registered;
        $('roster-unregistered').textContent = r.unregistered;
        $('roster-updated').textContent = r.updated_at ? 'Diperbarui ' + UI.formatWibDate(r.updated_at, true) : 'Belum diunggah';
    }
    function rosterResult(kind, title, lines) {
        const box = $('roster-result');
        box.className = 'result result--' + kind;
        box.textContent = '';
        box.appendChild(h('h2', { text: title }));
        if (lines && lines.length) {
            const ul = h('ul');
            lines.forEach(function (t) { ul.appendChild(h('li', { text: t })); });
            box.appendChild(ul);
        }
        box.hidden = false;
    }
    if (NON) {
        $('student-search').addEventListener('input', render);
        $('student-filter').addEventListener('change', render);
        load();
        setInterval(load, 15000);
        return;
    }
    $('roster-file').addEventListener('change', function () {
        const f = $('roster-file').files[0];
        $('roster-file-name').textContent = f ? f.name + ' · ' + Math.max(1, Math.round(f.size / 1024)) + ' KB' : 'Belum ada file dipilih';
        $('roster-upload').disabled = !f;
    });
    $('roster-form').addEventListener('submit', async function (e) {
        e.preventDefault();
        const f = $('roster-file').files[0];
        if (!f) return;
        const data = new FormData();
        data.append('file', f);
        $('roster-upload').disabled = true;
        try {
            const r = await UI.postForm('/api/admin/roster', data);
            if (!r.success) {
                rosterResult('danger', r.error || 'Unggah gagal.', r.rejected);
                return;
            }
            showRoster(r);
            const title = r.added + ' baru, ' + r.renamed + ' nama diperbarui' +
                (r.rejected_count ? ', ' + r.rejected_count + ' baris ditolak' : '');
            const more = r.rejected_count > r.rejected.length ? ['… dan ' + (r.rejected_count - r.rejected.length) + ' baris lain'] : [];
            rosterResult(r.rejected_count ? 'warn' : 'ok', title, r.rejected.concat(more));
            load();
        } catch (err) {
            rosterResult('danger', 'Tidak dapat menghubungi server. Coba lagi.');
        } finally {
            $('roster-upload').disabled = !$('roster-file').files[0];
        }
    });

    $('student-search').addEventListener('input', render);
    $('student-filter').addEventListener('change', render);
    load();
    loadRoster();
    setInterval(load, 15000);
})();
