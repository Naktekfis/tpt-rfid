/* "Hubungkan HP" dialog (canvas page 5, R2StTautkanHP / R2HPTautkanHP): a QR the
 * borrower scans with the phone camera to make a passkey at /t/<token>.
 * PhoneLink.open(request, who) resolves with the link token once the phone is
 * linked, or null if the admin closed it first.
 *   request: {student_id} (existing account; relinking revokes the old passkey),
 *            {nim} or {kind: 'non', name} (registration: the passkey waits for Daftar).
 *   who:     {name, nim} for the copy.
 * The link token lives 120 s; it is renewed silently (no countdown, round 5). */
(function () {
    'use strict';
    const UI = window.UI;
    const h = UI.h;

    // "Dr. Hendra Wijaya" -> "Hendra": skip titles ending with a dot.
    function firstName(name) {
        const words = String(name || '').split(/\s+/).filter(Boolean);
        return words.find(function (w) { return !/\.$/.test(w); }) || words[0] || 'Peminjam';
    }

    let dialog = null;
    function build() {
        if (dialog) return dialog;
        dialog = h('dialog', { class: 'dialog dialog--wide sheet tq', 'aria-labelledby': 'tq-title' },
            h('div', { class: 'dialog__head' },
                h('h2', { id: 'tq-title', text: 'Hubungkan HP' }),
                h('button', { type: 'button', class: 'dialog__close', 'aria-label': 'Tutup', 'data-close': '' }, '×')),
            h('div', { class: 'tq__body' },
                h('div', { class: 'tq__stage' },
                    h('div', { class: 'tq__box' }, h('img', { class: 'tq__qr', alt: 'QR Hubungkan HP' })),
                    h('div', { class: 'tq__ok', hidden: '', 'aria-hidden': 'true', text: '\u2713' }),
                    h('p', { class: 'tq__title' }),
                    h('p', { class: 'tq__sub' })),
                h('div', { class: 'tq__side' },
                    h('div', { class: 'tq__who' }, h('strong'), h('span', { class: 'sub num' }), h('span', { class: 'tq__tag' })),
                    h('section', { class: 'tq__steps' }, h('h3'), h('ol')),
                    h('div', { class: 'tq__foot' },
                        h('span', { class: 'tq__wait', role: 'status' }),
                        h('button', { type: 'button', class: 'btn btn--secondary', 'data-close': '' }, 'Batal')))));
        document.body.appendChild(dialog);
        dialog.addEventListener('click', function (e) {
            if (e.target.closest('[data-close]')) dialog.close();
        });
        return dialog;
    }

    function setText(sel, text) { dialog.querySelector(sel).textContent = text; }

    function open(request, who) {
        build();
        const first = firstName(who.name);
        const box = dialog.querySelector('.tq__box');
        const ok = dialog.querySelector('.tq__ok');
        const closeBtn = dialog.querySelector('.tq__foot .btn');
        const steps = dialog.querySelector('.tq__steps ol');
        dialog.classList.remove('is-done');
        box.hidden = false;
        ok.hidden = true;
        setText('.tq__who strong', who.name || '');
        setText('.tq__who .sub', who.nim || '');
        setText('.tq__tag', 'Menunggu HP');
        setText('.tq__title', 'Minta ' + first + ' men-scan QR ini');
        setText('.tq__sub', 'Cukup kamera bawaan HP, tanpa aplikasi. HP harus memakai kunci layar.');
        setText('.tq__steps h3', 'Langkah di HP ' + first);
        steps.textContent = '';
        [first + ' membuka kamera HP-nya dan men-scan QR ini.',
            first + ' mengetuk tautan, lalu membuat passkey dengan sidik jari, wajah, atau PIN HP-nya.',
            'HP ' + first + ' menampilkan HP terhubung. Layar ini berubah sendiri.']
            .forEach(function (t) { steps.appendChild(h('li', { text: t })); });
        setText('.tq__wait', 'Menunggu HP ' + first);
        closeBtn.textContent = 'Batal';
        dialog.querySelector('.tq__qr').removeAttribute('src');

        let token = null;
        let done = false;
        let timer = null;
        let closeTimer = null;
        const gen = {};
        dialog._gen = gen;

        async function start() {
            let r;
            try {
                r = await UI.postJSON('/api/admin/phone-link/start', request);
            } catch (e) {
                r = { error: 'Tidak dapat menghubungi server.' };
            }
            if (dialog._gen !== gen || !dialog.open) return;
            if (!r.qr) {
                setText('.tq__wait', r.error || 'Gagal membuat QR. Tutup lalu coba lagi.');
                return;
            }
            token = r.token;
            dialog.querySelector('.tq__qr').src = r.qr;
            poll();
        }
        async function poll() {
            timer = setTimeout(async function () {
                if (dialog._gen !== gen || !dialog.open) return;
                let st;
                try {
                    st = await UI.fetchJSON('/api/admin/phone-link/' + encodeURIComponent(token) + '/status');
                } catch (e) {
                    poll();
                    return;
                }
                if (dialog._gen !== gen || !dialog.open) return;
                if (st.status === 'done') { linked(); return; }
                if (st.status === 'expired') { start(); return; }  // a fresh QR, silently
                poll();
            }, 2000);
        }
        function linked() {
            done = true;
            dialog.classList.add('is-done');
            box.hidden = true;
            ok.hidden = false;
            setText('.tq__tag', 'HP terhubung');
            setText('.tq__title', 'HP ' + first + ' terhubung');
            setText('.tq__sub', 'Passkey tersimpan di HP ' + first + '. Mulai sekarang ' + first + ' bisa pinjam lewat QR login di station.');
            setText('.tq__wait', request.student_id ? '' : 'Kembali ke formulir dalam 3 detik.');
            closeBtn.textContent = 'Selesai';
            closeTimer = setTimeout(function () { if (dialog.open) dialog.close(); }, 3000);
        }

        return new Promise(function (resolve) {
            dialog.addEventListener('close', function closed() {
                dialog.removeEventListener('close', closed);
                clearTimeout(timer);
                clearTimeout(closeTimer);
                dialog._gen = null;
                resolve(done ? token : null);
            });
            dialog.showModal();
            start();
        });
    }

    window.PhoneLink = { open: open, firstName: firstName };
})();
