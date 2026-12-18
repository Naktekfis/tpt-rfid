/*
 * /admin/login: "Masuk dengan wajah" when face login is available, with the
 * station camera, on the station screen only. On the station the PIN form stays
 * hidden until face login fails PIN_AFTER_FAILS times (or is unavailable).
 */
(function () {
    'use strict';

    const UI = window.UI;
    const $ = function (id) { return document.getElementById(id); };
    // shortcut: counted in this page only (reload resets it) and the PIN API is not gated; it only tidies the station screen.
    const PIN_AFTER_FAILS = 3;
    let fails = 0;

    // afterFails: the station gave up on the face; the face button goes and a notice says why.
    function showPin(afterFails) {
        $('login-form').hidden = false;
        if (!afterFails) {
            if (document.querySelector('.login--station')) $('login-lead').textContent = 'Masuk dengan wajah belum tersedia. Masuk dengan PIN.';
            return;
        }
        $('face-login').hidden = true;
        $('face-fail').hidden = false;
        $('login-lead').hidden = true;
        document.querySelector('.page.login').classList.add('is-typing');
    }

    async function init() {
        let status = {};
        try {
            status = await UI.fetchJSON('/api/admin/face/status');
        } catch (e) {
            // timeout or network error: fall through to the PIN
        }
        if (!status.success || !status.available || !status.local) {
            showPin(false);  // no face login here (PC, phone, camera off): the PIN is the way in
            return;
        }
        $('face-login').hidden = false;
        const start = $('face-start');
        start.addEventListener('click', async function () {
            start.hidden = true;
            // Station CSS moves the camera into the dark hero meanwhile.
            const page = document.querySelector('.page.login');
            page.classList.add('is-face');
            const a = await window.FaceAttempt.run('/api/admin/face/login/start', {}, {
                live: $('face-live'),
                stream: $('face-stream'),
                instruction: $('face-instruction'),
                hint: $('face-hint'),
                error: $('face-error'),
                cancel: $('face-cancel'),
            });
            page.classList.remove('is-face');
            if (a && a.state === 'passed') {
                window.location.href = '/admin';
                return;
            }
            start.hidden = false;
            $('face-start-label').textContent = 'Coba lagi dengan wajah';
            if (a && a.state === 'failed' && ++fails >= PIN_AFTER_FAILS) showPin(true);
        });
    }

    init();
})();
