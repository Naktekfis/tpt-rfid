/* Admin registration (/admin/register, canvas page 5): four required steps,
 * Daftar only when all are done. 1 NIM from the Daftar NIM (name and email
 * come from the server), 2 face photo, 3 one fresh card read (any NFC card),
 * 4 Hubungkan HP: a passkey made on the borrower's phone (static/js/phone_link.js),
 * held by the server until Daftar. On the station the NIM is typed on a pad
 * that opens when the field is tapped, the photo comes from the station camera
 * (guided 3-2-1 with reader beeps) and the card from its reader. Off the
 * station (remotePhoto) the photo comes from this device's camera and the card
 * only from an Android phone with NFC ("Baca dengan HP ini"): no card
 * registration from a PC. nonStudent (/admin/register/non): category, name,
 * email and unit replace the NIM. */
(function () {
    'use strict';
    const UI = window.UI;
    const CFG = window.REGISTER_CONFIG || {};
    const $ = function (id) { return document.getElementById(id); };
    let token = null;
    let ready = false;
    let timer = null;
    let expiresAt = 0;
    let generation = 0;
    let saving = false;
    // Face photo: required only when the server says the camera can take it.
    let photoRequired = false;
    let photoToken = null;
    let photoReady = false;
    let photoGen = 0;
    const REMOTE = !!CFG.remotePhoto;
    let cam = null;  // remote: this device's camera while a photo is taken
    let nimOk = false;   // in the Daftar NIM and not registered yet
    let nimName = '';
    let phoneToken = null;  // passkey linked for this form (step 4)
    let nimCheck = 0;
    // Phone NFC: the Android app's native reader, else Web NFC (static/js/nfc-adapter.js).
    const PHONE_NFC = !!CFG.admin && !!window.TptNfc && window.TptNfc.isAvailable();
    let viaPhone = false;  // token came from this phone, not the station reader
    let phoneScan = null;  // AbortController of a running phone NFC scan

    // Step cues: a check on finished steps, the next open one filled in.
    const NON = !!CFG.nonStudent;
    const WHO = NON ? 'peminjam' : 'mahasiswa';
    function nameOk() { return !!$('nm-name').value.trim(); }
    function emailOk() { return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test($('nm-email').value.trim()); }
    function dataDone() {
        return !!CFG.student || nimOk || (NON && nameOk() && emailOk());
    }
    function person() {
        if (CFG.student) return CFG.student;
        return NON ? { name: $('nm-name').value.trim(), nim: '' } : { name: nimName, nim: $('nim').value.trim() };
    }
    function first() { return window.PhoneLink.firstName(person().name || WHO); }
    function updateSteps() {
        const steps = [['step-nim', dataDone()]];
        if (!CFG.student) steps.push(['step-photo', photoReady]);
        steps.push(['step-card', ready]);
        if (!CFG.student) steps.push(['step-phone', !!phoneToken]);
        let next = true;
        steps.forEach(function (st) {
            const el = $(st[0]);
            if (!el) return;
            el.classList.toggle('is-done', st[1]);
            el.classList.toggle('is-next', !st[1] && next);
            if (!st[1]) next = false;
        });
    }

    function updateSubmit() {
        updateSteps();
        const phoneOk = !!CFG.student || !!phoneToken;
        $('form-submit').disabled = !ready || saving || !dataDone() || (photoRequired && !photoReady) || !phoneOk;
        const todo = CFG.student ? [!ready && 'baca kartu'] : [
            !dataDone() && (NON ? 'isi data diri' : 'isi NIM'),
            photoRequired && !photoReady && 'ambil foto wajah',
            !ready && 'baca kartu',
            !phoneOk && 'hubungkan HP ' + (dataDone() ? first() : WHO),
        ];
        const missing = todo.filter(Boolean);
        const total = todo.length;
        const box = $('form-missing');
        box.classList.toggle('reg-ok', !missing.length);
        box.textContent = saving ? '' : !missing.length ? (total > 1 ? 'Lengkap: ' + total + ' dari ' + total + ' langkah.' : '')
            : (total > 1 ? (total - missing.length) + ' dari ' + total + ' langkah. ' : '') + 'Tinggal ' + missing.join(', ') + '.';
        $('card-empty').textContent = ready ? 'Kartu terbaca \u2713' : 'Belum ada kartu';
        $('card-frame').classList.toggle('is-ready', ready);
        if ($('phone-frame')) {
            $('phone-frame').classList.toggle('is-ready', !!phoneToken);
            $('phone-empty').textContent = phoneToken ? 'HP terhubung \u2713' : 'Belum terhubung';
            $('phone-start').className = phoneToken ? 'textbtn' : 'btn btn--primary';
            $('phone-start').textContent = phoneToken ? 'Hubungkan ulang' : 'Hubungkan HP';
            $('phone-start').disabled = !dataDone() || saving;
            const f = dataDone() ? first() : WHO;
            $('phone-status').textContent = phoneToken
                ? 'HP ' + f + ' terhubung, passkey Orbit tersimpan di HP-nya. ' + f + ' bisa pinjam lewat QR login di station.'
                : dataDone() ? 'Minta ' + f + ' men-scan QR dengan kamera HP-nya, tanpa aplikasi. HP-nya harus memakai kunci layar.'
                    : (NON ? 'Isi data diri dulu' : 'Isi NIM dulu') + ', lalu minta ' + WHO + ' men-scan QR dengan kamera HP-nya.';
        }
    }

    async function linkPhone() {
        const who = person();
        const req = NON ? { kind: 'non', name: who.name } : { nim: who.nim };
        const token = await window.PhoneLink.open(req, who);
        if (token) phoneToken = token;
        updateSubmit();
    }

    function photoStatus(text, hint) {
        $('photo-status').textContent = text;
        $('photo-hint').textContent = hint || '';
    }

    function stopPhotoStream() {
        $('photo-stream').removeAttribute('src');  // closes the MJPEG connection
        $('photo-live').hidden = true;
    }

    async function pollPhoto(current) {
        while (current === photoGen) {
            await new Promise(function (r) { setTimeout(r, 200); });
            if (current !== photoGen) return;
            let res;
            try {
                res = await UI.fetchJSON('/api/register/photo?token=' + encodeURIComponent(photoToken));
            } catch (e) {
                continue;
            }
            if (current !== photoGen) return;
            if (!res.success) {
                stopPhotoStream();
                $('photo-empty').hidden = false;
                photoStatus(res.error || 'Foto gagal. Ulangi.');
                $('photo-start').disabled = false;
                return;
            }
            $('photo-count').textContent = res.countdown || '';
            if (res.state === 'running') {
                photoStatus(res.instruction, res.hint);
                continue;
            }
            stopPhotoStream();
            $('photo-start').disabled = false;
            $('photo-start').textContent = 'Ulangi foto';
            if (res.state === 'ready') {
                photoReady = true;
                $('photo-preview').src = '/api/register/photo/preview?token=' + encodeURIComponent(photoToken) + '&t=' + Date.now();
                $('photo-preview').hidden = false;
                photoStatus('Foto tersimpan. Ulangi kalau kurang jelas.');
            } else {
                photoStatus(res.instruction);
                $('photo-empty').hidden = false;
            }
            updateSubmit();
            return;
        }
    }

    async function startPhoto() {
        photoGen += 1;
        const current = photoGen;
        photoReady = false;
        updateSubmit();
        $('photo-start').disabled = true;
        $('photo-preview').hidden = true;
        $('photo-empty').hidden = true;
        $('form-error').textContent = '';
        let res;
        try {
            res = await UI.postJSON('/api/register/photo/start', {});
        } catch (e) {
            res = { success: false, error: 'Tidak dapat menghubungi server.' };
        }
        if (current !== photoGen) return;
        if (!res.success) {
            photoStatus(res.error || 'Kamera belum siap. Coba lagi.');
            $('photo-empty').hidden = false;
            $('photo-start').disabled = false;
            return;
        }
        photoToken = res.token;
        $('photo-live').hidden = false;
        $('photo-stream').src = '/camera/stream';
        photoStatus(res.instruction, res.hint);
        pollPhoto(current);
    }

    function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
    function closeCam() {
        if (cam) cam.close();
        cam = null;
        $('photo-live').hidden = true;
        $('photo-count').textContent = '';
    }

    // Remote: "Lihat ke kamera", 3-2-1 on screen, one JPEG posted to the server.
    async function startDevicePhoto() {
        photoGen += 1;
        const current = photoGen;
        closeCam();
        photoReady = false;
        photoToken = null;
        updateSubmit();
        $('photo-start').disabled = true;
        $('photo-preview').hidden = true;
        $('photo-empty').hidden = true;
        $('form-error').textContent = '';
        const done = function (text, hint) {
            closeCam();
            photoStatus(text, hint);
            $('photo-empty').hidden = photoReady;
            $('photo-start').disabled = false;
            updateSubmit();
        };
        $('photo-live').hidden = false;
        try {
            cam = await window.DeviceCamera.open({ live: $('photo-live'), stream: $('photo-stream') });
        } catch (e) {
            if (current === photoGen) {
                done(e.message, 'Foto wajib diisi. Izinkan kamera lalu ulangi, atau daftar dari perangkat berkamera.');
            }
            return;
        }
        photoStatus('Lihat ke kamera');
        await sleep(1000);
        for (let n = 3; n > 0; n--) {
            if (current !== photoGen) return;
            $('photo-count').textContent = n;
            photoStatus(String(n));
            await sleep(1000);
        }
        if (current !== photoGen) return;
        $('photo-count').textContent = '';
        photoStatus('Tahan…');
        let blob = null;
        for (let i = 0; i < 10 && !blob; i++) {
            blob = await window.DeviceCamera.grab(cam);
            if (!blob) await sleep(100);
        }
        if (current !== photoGen) return;
        closeCam();
        if (!blob) {
            done('Kamera tidak mengirim gambar. Ulangi.');
            return;
        }
        let res;
        try {
            const r = await fetch('/api/admin/register/photo', {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': UI.getCSRFToken(), 'Content-Type': 'image/jpeg' },
                body: blob,
            });
            res = await r.json();
        } catch (e) {
            res = { success: false, error: 'Tidak dapat menghubungi server.' };
        }
        if (current !== photoGen) return;
        if (!res.success) {
            done(res.error || 'Foto gagal. Ulangi.');
            return;
        }
        photoToken = res.token;
        photoReady = true;
        $('photo-preview').src = URL.createObjectURL(blob);
        $('photo-preview').hidden = false;
        $('photo-start').textContent = 'Ulangi foto';
        done('Foto tersimpan. Ulangi kalau kurang jelas.');
    }

    // A phone (touch screen) with a camera must take the photo; a PC may skip it.
    async function deviceHasCamera() {
        try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            return devices.some(function (d) { return d.kind === 'videoinput'; });
        } catch (e) {
            return false;
        }
    }
    async function initPhoto() {
        if (CFG.student || !$('photo-field')) return;
        let camera = false;
        if (REMOTE) {
            camera = await deviceHasCamera();
            photoRequired = true;
        } else {
            try {
                const res = await UI.fetchJSON('/api/register/photo/status');
                camera = !!(res.success && res.available);
            } catch (e) {
                camera = false;
            }
            photoRequired = camera;
        }
        $('photo-start').hidden = !camera;
        if (!camera) {
            photoStatus(REMOTE ? 'Perangkat ini tidak punya kamera. Daftar dari station atau HP admin.'
                : 'Kamera station tidak aktif. Foto boleh dilewati.');
        } else if (REMOTE) {
            photoStatus('Tekan Ambil foto, lalu arahkan kamera ke wajah ' + WHO + '. Foto diambil setelah hitungan 3-2-1.');
        }
        updateSubmit();
    }

    // KTM and other cards are one kind now (any NFC card).
    function noun() { return 'kartu'; }
    // The station reads with its own reader; off the station only a phone with NFC reads (no PC card registration).
    function readLabel() { return REMOTE ? 'Baca dengan HP ini' : 'Baca kartu'; }
    function idleText() {
        if (REMOTE && PHONE_NFC) return 'Tekan Baca dengan HP ini, lalu tempelkan kartu ' + WHO + ' di belakang HP ini, dekat kamera.';
        if (REMOTE) return 'Perangkat ini tidak bisa membaca kartu.';
        return 'Tekan Baca kartu, lalu tempelkan kartu ke pembaca kartu di samping layar.';
    }
    function readText() {
        const f = dataDone() ? first() : WHO;
        return 'Kartu ' + f + ' terbaca. ' + f + ' bisa pinjam di station cukup dengan menempelkan kartu.';
    }
    function status(message) { $('nfc-status').textContent = message; }
    function cancelServer(keepalive) {
        if (!token) return;
        fetch('/api/nfc/registration/cancel', {
            method: 'POST', credentials: 'same-origin', keepalive: keepalive,
            headers: { 'X-CSRFToken': UI.getCSRFToken(), 'Content-Type': 'application/json' },
            body: JSON.stringify({ nfc_token: token }),
        }).catch(function () { /* Server capture also expires after 120 seconds. */ });
    }
    function fail(field, message) {
        $('form-error').textContent = message;
        if (field) {
            $(field).setAttribute('aria-invalid', 'true');
            $(field).focus();
        }
    }
    function resetCapture(message) {
        ready = false;
        token = null;
        viaPhone = false;
        if (phoneScan) phoneScan.abort();
        phoneScan = null;
        if ($('nfc-phone')) $('nfc-phone').disabled = false;
        generation += 1;
        clearTimeout(timer);
        updateSubmit();
        if ($('nfc-start')) {
            $('nfc-start').disabled = false;
            $('nfc-start').textContent = readLabel();
        }
        status(message);
    }
    async function pollCapture(current) {
        if (current !== generation) return;
        if (Date.now() >= expiresAt) {
            resetCapture('Waktu pembacaan habis. Tekan ' + readLabel() + ', lalu tempelkan lagi.');
            return;
        }
        try {
            const res = await UI.fetchJSON('/api/nfc/registration');
            if (current !== generation) return;
            if (!res.success) {
                resetCapture(res.error || 'Pembacaan ' + noun() + ' berakhir. Silakan ulangi.');
                return;
            }
            ready = !!res.ready;
            updateSubmit();
            const n = noun();
            status(ready ? readText()
                : res.rejected ? res.rejected + '. Angkat kartu, lalu tempelkan lagi.'
                : res.connected ? 'Tempelkan ' + n + ' ke pembaca. Angkat kembali setelah terbaca.'
                    : 'Pembaca ' + n + ' belum tersambung. Periksa perangkat; pembacaan akan dilanjutkan.');
        } catch (e) {
            ready = false;
            updateSubmit();
            status('Koneksi ke server terputus. Mencoba lagi…');
        }
        if (current === generation) timer = setTimeout(function () { pollCapture(current); }, 750);
    }
    async function startCapture() {
        resetCapture('Menyiapkan pembaca ' + noun() + '…');
        const current = generation;
        $('nfc-start').disabled = true;
        $('form-error').textContent = '';
        try {
            // The admin start reads any chip (the admin checks the KTM by eye).
            const res = await UI.postJSON('/api/admin/cards/start');
            if (current !== generation) return;
            if (!res.success || !res.token) {
                resetCapture(res.error || 'Pembaca belum siap. Coba lagi.');
                return;
            }
            token = res.token;
            expiresAt = Date.now() + 120000;
            $('nfc-start').disabled = false;
            $('nfc-start').textContent = 'Baca ulang';
            pollCapture(current);
        } catch (e) {
            resetCapture('Tidak dapat menghubungi server. Coba lagi.');
        }
    }
    // Phone NFC (app bridge or Web NFC): the card serial ("04:c0:ff:ee") goes to the
    // admin-only endpoint, which validates it and returns a capture token.
    async function startPhoneRead() {
        resetCapture('Tempelkan kartu ' + (dataDone() ? first() : WHO) + ' di belakang HP ini, dekat kamera. Tahan diam sampai HP bergetar.');
        const current = generation;
        const ctl = new AbortController();
        phoneScan = ctl;
        $('nfc-phone').disabled = true;
        $('form-error').textContent = '';
        let serial, technologies;
        try {
            const read = await window.TptNfc.read({
                signal: ctl.signal,
                timeoutMs: 120000,
                onReadingError: function () { status('Kartu belum terbaca. Tahan ' + noun() + ' lebih lama di belakang HP.'); },
            });
            serial = read.uid;
            technologies = read.technologies;
        } catch (e) {
            if (current !== generation) return;
            resetCapture(e.name === 'NotAllowedError' ? 'Izin NFC ditolak. Izinkan NFC untuk situs ini, lalu ulangi.'
                : e.name === 'NotReadableError' || e.name === 'NotSupportedError' ? 'NFC HP ini mati atau tidak ada. Nyalakan NFC di pengaturan, lalu ulangi.'
                : e.name === 'AbortError' ? 'Waktu baca habis. Tekan Baca dengan HP ini, lalu tempelkan lagi.'
                : 'HP ini belum dapat membaca kartu. Coba lagi atau baca di station.');
            return;
        } finally {
            ctl.abort();
        }
        if (current !== generation) return;
        phoneScan = null;
        if (!serial) {
            resetCapture('Nomor kartu tidak terbaca. Tekan Baca dengan HP ini, lalu tempelkan lagi.');
            return;
        }
        let res;
        try {
            res = await UI.postJSON('/api/admin/nfc/phone-capture', { uid: serial, technologies: technologies });
        } catch (e) {
            res = { success: false, error: 'Tidak dapat menghubungi server. Coba lagi.' };
        }
        if (current !== generation) return;
        if (!res.success || !res.token) {
            resetCapture(res.error || 'Kartu tidak dapat dipakai. Coba lagi.');
            return;
        }
        token = res.token;
        viaPhone = true;
        expiresAt = Date.now() + 120000;
        ready = true;
        $('nfc-phone').disabled = false;
        updateSubmit();
        $('nfc-phone').textContent = 'Baca ulang';
        status(readText());
    }
    function validate() {
        if (CFG.student || nimOk) return true;
        if (NON) {
            if (!nameOk()) fail('nm-name', 'Isi nama lengkap.');
            else if (!emailOk()) fail('nm-email', 'Periksa email: contoh nama@itb.ac.id.');
            return nameOk() && emailOk();
        }
        fail('nim', $('nim').value.trim().length < 8 ? 'Ketik 8 digit NIM.' : 'Periksa NIM: harus ada di Daftar NIM dan belum terdaftar.');
        return false;
    }
    async function submit(ev) {
        ev.preventDefault();
        if (saving) return;
        $('form-error').textContent = '';
        if (!validate()) return;
        if (photoRequired && !photoReady) {
            fail(null, 'Ambil foto wajah terlebih dahulu.');
            $('photo-start').focus();
            return;
        }
        if (!ready || !token || Date.now() >= expiresAt) {
            resetCapture(readLabel() + ' terlebih dahulu.');
            return;
        }
        if (!CFG.student && !phoneToken) {
            fail(null, 'Hubungkan HP ' + first() + ' terlebih dahulu.');
            return;
        }
        saving = true;
        $('form-submit').disabled = true;
        if ($('nfc-start')) $('nfc-start').disabled = true;
        clearTimeout(timer);
        const current = generation;
        const phoneRead = viaPhone;
        try {
            let res;
            if (CFG.student) {
                res = await UI.postJSON('/api/admin/students/' + encodeURIComponent(CFG.student.student_id) + '/nfc',
                    { nfc_token: token });
            } else {
                const data = new FormData();
                if (NON) {
                    data.append('kind', 'non');
                    data.append('category', $('reg-form').elements.category.value);
                    ['name', 'email', 'unit'].forEach(function (k) { data.append(k, $('nm-' + k).value.trim()); });
                } else {
                    data.append('nim', $('nim').value.trim());
                }
                data.append('nfc_token', token);
                data.append('phone_token', phoneToken);
                if (photoRequired || photoReady) data.append('photo_token', photoToken);
                res = await UI.postForm('/api/register', data);
            }
            if (!res.success) {
                fail(null, res.error || 'Pendaftaran gagal. Coba lagi.');
                if (res.phone_missing) phoneToken = null;
                if (res.photo_missing) {
                    photoReady = false;
                    $('photo-preview').hidden = true;
                    $('photo-empty').hidden = false;
                    photoStatus('Foto kedaluwarsa. Ambil foto lagi.');
                }
                return;
            }
            generation += 1;
            const who = (res.student && res.student.name) || (CFG.student && CFG.student.name) || 'Peminjam';
            UI.flash(who + (CFG.student ? ': kartu tersimpan.' : ' terdaftar.'));
            location.href = CFG.listUrl;
        } catch (e) {
            fail(null, 'Tidak dapat menghubungi server. Periksa daftar Mahasiswa sebelum mengulangi pendaftaran.');
        } finally {
            saving = false;
            updateSubmit();
            if (current === generation) {
                if ($('nfc-start')) $('nfc-start').disabled = false;
                if (!phoneRead) pollCapture(current);
            }
        }
    }
    if ($('nfc-start')) $('nfc-start').addEventListener('click', startCapture);
    if ($('phone-start')) $('phone-start').addEventListener('click', linkPhone);
    if (PHONE_NFC) {
        $('nfc-phone').hidden = false;
        if ($('nfc-phone-hint')) $('nfc-phone-hint').hidden = true;
        $('nfc-phone').addEventListener('click', startPhoneRead);
    }
    if ($('photo-start')) $('photo-start').addEventListener('click', REMOTE ? startDevicePhoto : startPhoto);
    initPhoto();
    $('reg-form').addEventListener('submit', submit);
    // ---------- NIM: looked up in the Daftar NIM once the 8th digit is in ----------
    function nimMatch(kind, main, sub) {
        const box = $('nim-match');
        box.textContent = '';
        if (!kind) return;
        const el = UI.h('div', { class: 'nim-match' + (kind === 'ok' ? '' : ' nim-match--' + kind) });
        if (kind === 'ok') {
            el.appendChild(UI.h('strong', { text: main }));
            el.appendChild(UI.h('span', { class: 'sub num', text: sub }));
        } else {
            el.textContent = main;
        }
        box.appendChild(el);
    }
    async function checkNim() {
        if (CFG.student || NON) return;
        const nim = $('nim').value.trim();
        const current = ++nimCheck;
        nimOk = false;
        phoneToken = null;  // a passkey belongs to one NIM
        updateSubmit();
        if (!nim) { nimMatch(null); return; }
        if (!/^[0-9]*$/.test(nim)) { nimMatch('error', 'NIM hanya berisi angka.'); return; }
        if (nim.length < 8) { nimMatch('wait', 'Ketik ' + (8 - nim.length) + ' digit lagi.'); return; }
        if (!/^133[0-9]{5}$/.test(nim)) { nimMatch('error', 'NIM harus 8 digit angka dan diawali 133.'); return; }
        try {
            const res = await UI.fetchJSON('/api/admin/roster/' + encodeURIComponent(nim));
            if (current !== nimCheck) return;
            if (!res.success || !res.valid) nimMatch('error', 'NIM harus 8 digit angka dan diawali 133.');
            else if (!res.in_roster) nimMatch('error', 'NIM ' + nim + ' belum ada di Daftar NIM.');
            else if (res.taken) nimMatch('error', (res.taken_name || res.name) + ' (' + nim + ') sudah terdaftar.');
            else { nimOk = true; nimName = res.name; nimMatch('ok', res.name, res.email); }
        } catch (e) {
            if (current === nimCheck) nimMatch('error', 'Tidak dapat memeriksa NIM. Coba lagi.');
        }
        if (nimOk || nim.length < 8) $('nim').removeAttribute('aria-invalid');
        else $('nim').setAttribute('aria-invalid', 'true');
        updateSubmit();
    }
    if (NON) {
        ['nm-name', 'nm-email'].forEach(function (id) {
            $(id).addEventListener('input', function () {
                $(id).removeAttribute('aria-invalid');
                updateSubmit();
            });
        });
    } else if (!CFG.student) {
        $('nim').addEventListener('input', function () {
            $('nim').removeAttribute('aria-invalid');
            checkNim();
        });
        // Station: the pad opens when the field is tapped and closes on Selesai or a tap elsewhere.
        const pad = $('nim-pad');
        if (pad) {
            const openPad = function (open) {
                pad.hidden = !open;
                $('nim').classList.toggle('is-typing', open);
                $('nim').setAttribute('aria-expanded', open ? 'true' : 'false');
            };
            $('nim').addEventListener('click', function () { openPad(true); });
            $('nim-pad-done').addEventListener('click', function () { openPad(false); });
            document.addEventListener('click', function (e) {
                if (!pad.hidden && !pad.contains(e.target) && e.target !== $('nim')) openPad(false);
            });
            // Keys react on touch-down; click stays for keyboard users.
            const press = function (e) {
                const key = e.target.closest('[data-key]');
                if (!key) return;
                if (e.type === 'pointerdown') e.preventDefault();
                else if (e.detail !== 0) return;  // pointer click already handled on pointerdown
                const v = $('nim').value;
                const k = key.dataset.key;
                $('nim').value = k === 'C' ? '' : k === 'B' ? v.slice(0, -1) : (v + k).slice(0, 8);
                $('nim').dispatchEvent(new Event('input'));
            };
            pad.addEventListener('pointerdown', press);
            pad.addEventListener('click', press);
        }
    }
    resetCapture(idleText());
    updateSubmit();
    window.addEventListener('pagehide', function () {
        photoGen += 1;
        if (cam) cam.close();
        generation += 1;
        clearTimeout(timer);
        cancelServer(true);
    });
})();
