/*
 * Lainnya ▸ Photobooth: pick theme, number of photos and logo band, preview
 * the overlay, then open the full-screen booth on the station.
 */
(function () {
    'use strict';

    const KEY = 'photobooth-layout';
    const BANDS = { top: 'Atas', middle: 'Tengah', bottom: 'Bawah' };
    const theme = document.getElementById('pb-theme');
    const count = document.getElementById('pb-count');
    const band = document.getElementById('pb-band');
    const preview = document.getElementById('pb-preview');
    const caption = document.getElementById('pb-preview-cap');
    const openBtn = document.getElementById('pb-open');
    const errorBox = document.getElementById('pb-error');
    let layouts = [];

    function titleCase(s) {
        return s.split('-').map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1); }).join(' ');
    }

    function radios(box, name, values, label, checked) {
        box.textContent = '';
        box.setAttribute('role', 'radiogroup');
        values.forEach(function (v) {
            const input = UI.h('input', { class: 'visually-hidden', type: 'radio', name: name, value: String(v) });
            input.checked = String(v) === String(checked);
            input.addEventListener('change', update);
            box.appendChild(UI.h('label', {}, input, UI.h('span', { text: label(v) })));
        });
    }

    function value(box) {
        const c = box.querySelector('input:checked');
        return c ? c.value : null;
    }

    function current() {
        const t = value(theme), n = value(count), b = value(band);
        return layouts.filter(function (l) {
            return l.theme === t && String(l.count) === n && l.band === b;
        })[0] || null;
    }

    function update() {
        const lay = current();
        if (openBtn) openBtn.disabled = !lay || openBtn.dataset.unavailable === '1';
        if (!lay) {
            preview.removeAttribute('src');
            caption.textContent = 'Kombinasi ini belum punya overlay.';
            return;
        }
        preview.src = lay.url;
        caption.textContent = titleCase(lay.theme) + ' · ' + lay.count + ' foto · logo ' + BANDS[lay.band].toLowerCase();
        try { localStorage.setItem(KEY, lay.id); } catch (e) { /* private mode */ }
    }

    function uniq(list) {
        return list.filter(function (v, i) { return list.indexOf(v) === i; });
    }

    async function load() {
        // The station picker (/photobooth) embeds the list; the admin page fetches it.
        const embedded = document.getElementById('pb-layouts');
        const res = embedded ? JSON.parse(embedded.textContent) : await UI.fetchJSON('/api/admin/photobooth/layouts');
        if (!res.success) {
            errorBox.textContent = res.error || 'Gagal memuat overlay.';
            errorBox.hidden = false;
            return;
        }
        layouts = res.layouts;
        if (openBtn && !res.available) openBtn.dataset.unavailable = '1';
        if (!layouts.length) {
            errorBox.textContent = 'Belum ada overlay di static/photobooth/overlays.';
            errorBox.hidden = false;
            return;
        }
        let saved = null;
        try { saved = localStorage.getItem(KEY); } catch (e) { /* private mode */ }
        const start = layouts.filter(function (l) { return l.id === saved; })[0] || layouts[0];
        radios(theme, 'theme', uniq(layouts.map(function (l) { return l.theme; })), titleCase, start.theme);
        radios(count, 'count', uniq(layouts.map(function (l) { return l.count; })).sort(), function (n) { return n + ' foto'; }, start.count);
        radios(band, 'band', ['top', 'middle', 'bottom'], function (b) { return BANDS[b]; }, start.band);
        update();
    }

    if (openBtn) {
        openBtn.addEventListener('click', function () {
            const lay = current();
            if (lay) window.location.href = (openBtn.dataset.href || '/admin/photobooth/booth') + '?layout=' + encodeURIComponent(lay.id);
        });
    }

    load().catch(function () {
        errorBox.textContent = 'Gagal memuat overlay.';
        errorBox.hidden = false;
    });
})();
