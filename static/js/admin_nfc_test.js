/* Phone NFC check (/admin/nfc-test): lists what this phone reads from a card
 * (Web NFC in Chrome, or the Android app's native reader). Display only: nothing is sent to the server or stored. */
(function () {
    'use strict';
    const $ = function (id) { return document.getElementById(id); };
    let controller = null;
    let empty = true;

    function log(text) {
        if (empty) { $('nfc-log').textContent = ''; empty = false; }
        const tr = document.createElement('tr');
        const time = document.createElement('td');
        time.textContent = new Date().toLocaleTimeString('id-ID');
        const what = document.createElement('td');
        what.style.whiteSpace = 'pre-wrap';
        what.textContent = text;
        tr.append(time, what);
        $('nfc-log').prepend(tr);
    }
    function scanning(on, text) {
        $('nfc-scan').hidden = on;
        $('nfc-stop').hidden = !on;
        $('nfc-state').textContent = text;
    }

    function describe(record) {
        let line = 'recordType: ' + record.recordType + (record.mediaType ? ', mediaType: ' + record.mediaType : '');
        if (record.data && (record.recordType === 'text' || record.recordType === 'url')) {
            try {
                line += '\n  teks: ' + new TextDecoder(record.encoding || 'utf-8').decode(record.data);
            } catch (e) { /* not decodable as text: type only */ }
        }
        return line;
    }

    async function start() {
        controller = new AbortController();
        const reader = new NDEFReader();
        reader.onreading = function (ev) {
            const records = ev.message && ev.message.records ? Array.from(ev.message.records) : [];
            log('Kartu terbaca. serialNumber: ' + (ev.serialNumber || '(kosong)') +
                (records.length ? '\n' + records.map(describe).join('\n') : '\n(tanpa record NDEF)'));
        };
        reader.onreadingerror = function () {
            log('Kartu terdeteksi tetapi tidak bisa dibaca (bukan NDEF)');
        };
        scanning(true, 'Menyiapkan NFC…');
        try {
            await reader.scan({ signal: controller.signal });
            scanning(true, 'Tempelkan kartu ke bagian belakang HP.');
        } catch (e) {
            log('Gagal mulai: ' + e.name + ': ' + e.message);
            scanning(false, 'NFC tidak berjalan.');
        }
    }

    // Android app: the native reader gives the UID and the chip's technologies only, never NDEF records.
    async function startNative() {
        controller = new AbortController();
        const signal = controller.signal;
        scanning(true, 'Tempelkan kartu ke bagian belakang HP.');
        while (!signal.aborted) {
            try {
                const tag = await window.TptNfc.readNative({ signal: signal, timeoutMs: 60000 });
                log('Kartu terbaca (aplikasi Android, UID saja; record NDEF tidak dibaca). UID: ' + tag.uid +
                    '\nteknologi: ' + (tag.technologies.join(', ') || '(tidak ada)') +
                    '\n(teknologi tidak membuktikan kartu adalah KTM asli)');
                await new Promise(function (r) { setTimeout(r, 1000); });  // lift the card before the next read
            } catch (e) {
                if (signal.aborted) return;
                if (e.code === 'TIMEOUT') continue;
                log('Gagal: ' + (e.code || e.name) + ': ' + e.message);
                scanning(false, e.code === 'NFC_DISABLED' ? 'NFC mati. Nyalakan NFC di pengaturan HP.' : 'NFC tidak berjalan.');
                return;
            }
        }
    }

    if (window.TptNfc && window.TptNfc.isNative()) {
        $('nfc-scan').hidden = false;
        $('nfc-scan').addEventListener('click', startNative);
    } else if (!('NDEFReader' in window)) {
        $('nfc-unsupported').hidden = false;
        return;
    } else {
        $('nfc-scan').hidden = false;
        $('nfc-scan').addEventListener('click', start);  // scan() needs a user gesture
    }
    $('nfc-stop').addEventListener('click', function () {
        if (controller) controller.abort();
        controller = null;
        scanning(false, 'Berhenti.');
        log('Pembacaan dihentikan.');
    });
})();
