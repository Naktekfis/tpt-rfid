/*
 * Full-screen photobooth on the station. The live preview is one MJPEG
 * stream (/camera/stream) drawn into a canvas per slot, cropped and mirrored
 * like the final strip; the shots themselves are taken by the server
 * (/api/photobooth/*). Each shot starts with a press ("Mulai foto" for the
 * first, "Ambil foto N" after that), then the server counts down; the page
 * polls, then shows the finished strip with a QR to /pb/<token>.
 */
(function () {
    'use strict';

    const IDLE_RETURN_MS = 60000;
    const EXIT_ARM_MS = 3000;   // second tap must come within this
    const root = document.getElementById('booth');
    const layoutId = root.dataset.layout;
    const total = +root.dataset.count;
    const stream = document.getElementById('stream');
    const slotsBox = document.getElementById('slots');
    const overlay = document.getElementById('overlay');
    const result = document.getElementById('result');
    const countEl = document.getElementById('count');
    const flashEl = document.getElementById('flash');
    const dots = document.getElementById('dots');
    const views = ['idle', 'shoot', 'done', 'error'];
    const $ = function (id) { return document.getElementById(id); };

    let canvases = [];
    let frozen = [];      // slot i keeps its last picture once shot
    let active = -1;      // slot being shot; -1 = all live
    let capture = null;   // server capture token
    let photoToken = null;
    let lastFlash = 0;
    let pollTimer = null;
    let idleTimer = null;

    function show(name) {
        views.forEach(function (v) { $('view-' + v).hidden = v !== name; });
    }

    // ---------- live preview ----------

    async function loadSlots() {
        const res = await UI.fetchJSON('/api/photobooth/slots/' + encodeURIComponent(layoutId));
        if (!res.success) throw new Error(res.error || 'Overlay tidak terbaca.');
        slotsBox.textContent = '';
        canvases = res.slots.map(function (b) {
            const c = document.createElement('canvas');
            c.width = Math.round(b[2] / 2);  // half resolution is plenty on screen
            c.height = Math.round(b[3] / 2);
            c.className = 'booth__slot';
            c.style.left = (100 * b[0] / res.width) + '%';
            c.style.top = (100 * b[1] / res.height) + '%';
            c.style.width = (100 * b[2] / res.width) + '%';
            c.style.height = (100 * b[3] / res.height) + '%';
            slotsBox.appendChild(c);
            return c;
        });
        frozen = canvases.map(function () { return false; });
    }

    function drawCover(canvas) {
        const sw = stream.naturalWidth, sh = stream.naturalHeight;
        if (!sw || !sh) return;
        const ctx = canvas.getContext('2d');
        const target = canvas.width / canvas.height;
        let cw = sw, ch = sh, x = 0, y = 0;
        if (sw / sh > target) { cw = sh * target; x = (sw - cw) / 2; } else { ch = sw / target; y = (sh - ch) / 2; }
        ctx.save();
        ctx.translate(canvas.width, 0);
        ctx.scale(-1, 1);  // mirror, like the strip
        try { ctx.drawImage(stream, x, y, cw, ch, 0, 0, canvas.width, canvas.height); } catch (e) { /* frame not ready */ }
        ctx.restore();
    }

    function tick() {
        canvases.forEach(function (c, i) {
            if (frozen[i]) return;
            if (active === -1 || i === active) drawCover(c);
        });
        requestAnimationFrame(tick);
    }

    // ---------- session ----------

    function resetStage() {
        result.hidden = true;
        overlay.hidden = false;
        slotsBox.hidden = false;
        frozen = canvases.map(function () { return false; });
        active = -1;
        countEl.hidden = true;
    }

    function toIdle() {
        clearTimeout(idleTimer);
        clearTimeout(pollTimer);
        capture = null;
        photoToken = null;
        resetStage();
        show('idle');
    }

    function renderDots(shot) {
        dots.textContent = '';
        for (let i = 0; i < total; i++) {
            dots.appendChild(UI.h('li', { class: i < shot ? 'is-done' : (i === shot ? 'is-now' : '') }));
        }
    }

    async function start() {
        resetStage();
        $('go').disabled = true;
        $('again').disabled = true;
        try {
            const res = await UI.postJSON('/api/photobooth/start', { layout: layoutId, shoot: true });
            if (!res.success) return fail(res.error || 'Tidak bisa memulai.');
            capture = res.token;
            lastFlash = 0;
            active = 0;
            $('shoot-title').textContent = 'Siap-siap…';
            $('shoot-lead').textContent = 'Lihat ke kamera dan tersenyumlah.';
            renderDots(0);
            show('shoot');
            poll();
        } finally {
            $('go').disabled = false;
            $('again').disabled = false;
        }
    }

    async function poll() {
        if (!capture) return;
        let res;
        try {
            res = await UI.fetchJSON('/api/photobooth/status/' + encodeURIComponent(capture));
        } catch (e) {
            pollTimer = setTimeout(poll, 400);
            return;
        }
        if (!res.success) return fail(res.error || 'Sesi foto hilang.');
        if (res.flash !== lastFlash) {
            // A shot was taken: freeze that slot, flash, move on.
            if (active >= 0 && active < canvases.length) frozen[active] = true;
            lastFlash = res.flash;
            flashEl.classList.remove('is-on');
            void flashEl.offsetWidth;
            flashEl.classList.add('is-on');
            active = res.shot < total ? res.shot : -2;
        }
        renderDots(res.shot);
        if (res.countdown) {
            countEl.textContent = res.countdown;
            countEl.hidden = false;
            $('shoot-title').textContent = 'Foto ' + (res.shot + 1) + ' dari ' + total;
        } else {
            countEl.hidden = true;
        }
        const waiting = res.state === 'running' && res.phase === 'waiting' && res.shot < total;
        $('shoot').hidden = !waiting;
        if (waiting) {
            $('shoot').textContent = 'Ambil foto ' + (res.shot + 1);
            $('shoot-title').textContent = 'Foto ' + res.shot + ' dari ' + total + ' selesai';
            $('shoot-lead').textContent = 'Tekan tombol kalau sudah siap untuk foto berikutnya.';
        } else if (res.countdown) {
            $('shoot-lead').textContent = 'Lihat ke kamera dan tersenyumlah.';
        }
        if (res.phase === 'composing') {
            $('shoot-title').textContent = 'Menyusun foto…';
            $('shoot-lead').textContent = 'Sebentar lagi.';
        }
        if (res.state === 'failed') return fail(res.error || 'Foto gagal.');
        if (res.state === 'ready') return done(res);
        pollTimer = setTimeout(poll, 200);
    }

    async function done(res) {
        capture = null;
        photoToken = res.photo_token;
        result.src = res.preview_url;
        result.hidden = false;
        overlay.hidden = true;
        slotsBox.hidden = true;
        $('qr').removeAttribute('src');
        $('done-note').textContent = '';
        show('done');
        const q = await UI.fetchJSON('/api/photobooth/photo/' + encodeURIComponent(photoToken) + '/qr');
        if (q.success) {
            $('qr').src = q.qr;
        } else {
            $('done-note').textContent = q.error || 'QR tidak bisa dibuat.';
        }
        idleTimer = setTimeout(toIdle, IDLE_RETURN_MS);
    }

    function fail(message) {
        capture = null;
        clearTimeout(pollTimer);
        resetStage();
        $('error-text').textContent = message;
        show('error');
        idleTimer = setTimeout(toIdle, IDLE_RETURN_MS);
    }

    $('go').addEventListener('click', start);
    $('shoot').addEventListener('click', async function () {
        if (!capture) return;
        $('shoot').hidden = true;
        const res = await UI.postJSON('/api/photobooth/shoot/' + encodeURIComponent(capture), {});
        if (!res.success && res.error) $('shoot-lead').textContent = res.error;
    });
    $('again').addEventListener('click', function () { clearTimeout(idleTimer); start(); });
    $('done').addEventListener('click', toIdle);
    $('retake').addEventListener('click', function () {
        clearTimeout(idleTimer);
        if (photoToken) UI.postJSON('/api/photobooth/photo/' + encodeURIComponent(photoToken) + '/delete', {}).catch(function () {});
        photoToken = null;
        start();
    });

    // ---------- exit: tap twice (a 3 s hold broke on touch screens) ----------

    (function () {
        const btn = $('exit');
        let armed = null;
        function disarm() { armed = null; btn.classList.remove('is-armed'); btn.textContent = 'Keluar'; }
        btn.addEventListener('click', async function () {
            if (!armed) {
                btn.classList.add('is-armed');
                btn.textContent = 'Ketuk lagi untuk keluar';
                armed = setTimeout(disarm, EXIT_ARM_MS);
                return;
            }
            clearTimeout(armed);
            btn.disabled = true;
            if (capture) await UI.postJSON('/api/photobooth/cancel/' + encodeURIComponent(capture), {}).catch(function () {});
            await UI.postJSON('/api/photobooth/exit', {}).catch(function () {});
            window.location.href = root.dataset.exit || '/admin/photobooth';
        });
    })();

    stream.addEventListener('error', function () {
        $('idle-note').textContent = 'Kamera belum mengirim gambar.';
        setTimeout(function () { stream.src = '/camera/stream?' + Date.now(); }, 3000);
    });
    stream.addEventListener('load', function () { $('idle-note').textContent = ''; });

    loadSlots().then(function () {
        show('idle');
        requestAnimationFrame(tick);
    }).catch(function (e) {
        $('error-text').textContent = e.message;
        show('error');
    });
})();
