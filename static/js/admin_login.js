/*
 * /admin/login: "Masuk dengan wajah" when face login is available, with the
 * kiosk camera, on the kiosk screen only. On the kiosk the PIN form stays
 * hidden until face login fails PIN_AFTER_FAILS times (or is unavailable).
 */
(function () {
    'use strict';

    const UI = window.UI;
    const $ = function (id) { return document.getElementById(id); };
    // shortcut: counted in this page only (reload resets it) and the PIN API is not gated; it only tidies the kiosk screen.
    const PIN_AFTER_FAILS = 3;
    let fails = 0;

    function showPin() {
        $('login-form').hidden = false;
        $('pin-label').hidden = false;
    }

    async function init() {
        let status = {};
        try {
            status = await UI.fetchJSON('/api/admin/face/status');
        } catch (e) {
            // timeout or network error: fall through to the PIN
        }
        if (!status.success || !status.available || !status.local) {
            showPin();  // no face login here (PC, phone, camera off): the PIN is the way in
            return;
        }
        $('face-login').hidden = false;
        const start = $('face-start');
        start.addEventListener('click', async function () {
            start.hidden = true;
            // Kiosk CSS moves the camera into the dark hero and hides the PIN form meanwhile.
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
            start.textContent = 'Coba lagi dengan wajah';
            if (a && a.state === 'failed' && ++fails >= PIN_AFTER_FAILS) showPin();
        });
    }

    init();
})();
