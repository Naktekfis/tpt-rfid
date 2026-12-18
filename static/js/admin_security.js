(function () {
    'use strict';
    const h = UI.h;
    const labels = {
        disabled: 'Pemantauan kamera dinonaktifkan', warming_up: 'Memeriksa kamera…',
        healthy: 'Kamera normal', unavailable: 'Kamera tidak tersedia',
        suspected_obstruction: 'Dugaan tertutup / cahaya kurang',
        camera_unavailable: 'Kamera tidak tersedia',
        camera_suspected_obstruction: 'Dugaan tertutup / cahaya kurang',
    };
    const photos = {
        pending: 'Foto sedang diproses', camera_unavailable: 'Kamera tidak tersedia',
        storage_full: 'Penyimpanan foto penuh', capture_failed: 'Pengambilan foto gagal',
        queue_full: 'Antrean foto penuh',
    };
    const clips = {
        recording: 'Klip sedang direkam', camera_unavailable: 'Klip: kamera tidak tersedia',
        storage_full: 'Klip: penyimpanan penuh', deleted_for_space: 'Klip dihapus (penyimpanan penuh)',
    };
    let player = null;
    // Clip player: frames are JPEGs at the offsets (s) from the event, played
    // in real time; the slider seeks. Negative time is before the alarm.
    function playClip(event, caption) {
        const offsets = event.clip.offsets;
        const base = '/api/admin/security/events/' + event.event_id + '/clip/';
        if (!player) {
            player = {
                img: h('img', { class: 'lightbox__img', alt: '' }),
                toggle: h('button', { type: 'button', class: 'btn btn--on-dark-secondary btn--sm' }),
                seek: h('input', { type: 'range', min: '0', step: '1', 'aria-label': 'Posisi klip', style: 'flex:1' }),
                time: h('span', { class: 'num' }),
                caption: h('span', { class: 'lightbox__caption' }),
            };
            player.dialog = h('dialog', { class: 'lightbox', 'aria-label': 'Klip video' },
                h('div', { class: 'lightbox__bar' }, player.caption,
                    h('button', { type: 'button', class: 'btn btn--on-dark-secondary btn--sm', text: 'Tutup',
                        onclick: function () { player.dialog.close(); } })),
                h('div', { class: 'lightbox__body' }, player.img),
                h('div', { class: 'lightbox__bar' }, player.toggle, player.seek, player.time));
            player.dialog.addEventListener('close', function () { clearTimeout(player.timer); player.img.removeAttribute('src'); });
            player.toggle.addEventListener('click', function () { player.playing ? stop() : play(); });
            player.seek.addEventListener('input', function () { stop(); show(Number(player.seek.value)); });
            document.body.appendChild(player.dialog);
        }
        function show(i) {
            player.index = i;
            player.img.src = player.base + i;
            player.seek.value = String(i);
            const t = player.offsets[i];
            player.time.textContent = (t < 0 ? '−' : '+') + Math.abs(t).toFixed(1).replace('.', ',') + ' s';
        }
        function stop() { player.playing = false; clearTimeout(player.timer); player.toggle.textContent = 'Putar'; }
        function play() {
            if (player.index >= player.offsets.length - 1) show(0);
            player.playing = true;
            player.toggle.textContent = 'Jeda';
            (function next() {
                const i = player.index + 1;
                if (!player.playing || i >= player.offsets.length) return stop();
                player.timer = setTimeout(function () { show(i); next(); },
                    (player.offsets[i] - player.offsets[i - 1]) * 1000);
            })();
        }
        stop();
        player.offsets = offsets;
        player.base = base;
        player.caption.textContent = caption + ' · waktu relatif terhadap kejadian';
        player.img.alt = caption;
        player.seek.max = String(offsets.length - 1);
        offsets.forEach(function (_, i) { new Image().src = base + i; });  // preload
        show(0);
        player.dialog.showModal();
        play();
    }
    function date(value) {
        if (!value) return '—';
        return new Date(value).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta' });
    }
    function alarmDate(value) { return value ? UI.formatWibDate(value) : '—'; }
    // A "Diambil tanpa izin" marker is passive: it ends when the tool is read on the rack.
    const ENDED = { returned: 'Kembali ke rak', late_identify: 'Dicatat sebagai pinjaman', admin: 'Ditutup admin' };
    function markerState(alarm) {
        return alarm.ended_at ? (ENDED[alarm.ended_by] || 'Selesai') + ' · ' + alarmDate(alarm.ended_at) : 'Belum kembali';
    }
    let openedHash = false;
    async function refresh() {
        try {
            const result = await UI.fetchJSON('/api/admin/security');
            if (!result.success) throw new Error(result.error || 'Data tidak dapat dimuat');
            const storageMessage = document.getElementById('security-error');
            storageMessage.hidden = !result.evidence_storage_error;
            storageMessage.textContent = 'Penyimpanan dokumentasi bermasalah. Alarm suara tetap aktif; penyimpanan akan dicoba kembali.';
            const condition = document.getElementById('security-condition');
            condition.textContent = labels[result.condition] || result.condition;
            const alarmMap = {};
            (result.alarms || []).forEach(function (a) { alarmMap[a.alarm_id] = a; });
            const rows = result.events || [];
            const seen = {};
            const body = document.getElementById('security-events');
            body.textContent = '';
            rows.forEach(function (event) {
                const alarm = alarmMap[event.alarm_id];
                if (event.alarm_id) seen[event.alarm_id] = true;
                const title = event.kind === 'tool_alarm' ? 'Diambil tanpa izin · ' + (event.tool_name || 'Alat #' + event.tool_id) : labels[event.kind];
                let photo = h('span', { text: photos[event.photo_status] || 'Foto tidak tersedia' });
                if (event.photo_status === 'captured') {
                    photo = h('a', { href: '/api/admin/security/events/' + event.event_id + '/photo', 'data-lightbox': title + ' · ' + date(event.started_at), text: 'Lihat foto' });
                }
                const clip = event.clip || {};
                let clipCell = null;
                if (clip.status === 'captured' && clip.offsets && clip.offsets.length) {
                    clipCell = h('button', { type: 'button', class: 'btn btn--secondary btn--sm', text: 'Putar klip' });
                    clipCell.addEventListener('click', function () { playClip(event, title + ' · ' + date(event.started_at)); });
                } else if (clips[clip.status]) {
                    clipCell = h('span', { class: 'muted', text: clips[clip.status] });
                }
                if (clipCell) photo = h('div', { class: 'toolbar', style: 'align-items:center' }, photo, clipCell);
                const resolved = alarm ? markerState(alarm)
                    : (event.recovered_at ? (event.recovery_reason === 'healthy' ? 'Kamera pulih · ' : 'Kondisi berubah · ') + date(event.recovered_at) : 'Gangguan masih aktif');
                if (event.kind === 'tool_alarm' && !openedHash && location.hash === '#clip-' + event.event_id &&
                    clip.status === 'captured' && clip.offsets && clip.offsets.length) {
                    openedHash = true;  // link from Alat / Home: open this clip once
                    playClip(event, title + ' · ' + date(event.started_at));
                }
                // Camera problems are checked by an admin; tool markers end by themselves.
                const action = event.kind === 'tool_alarm' ? h('span', { class: 'muted', text: '—' })
                    : event.acknowledged_at ? h('span', { text: 'Diperiksa · ' + date(event.acknowledged_at) })
                    : h('button', { type: 'button', class: 'btn btn--secondary btn--sm', text: 'Tandai diperiksa' });
                if (event.kind !== 'tool_alarm' && !event.acknowledged_at) action.addEventListener('click', async function () {
                    action.disabled = true;
                    try {
                        const response = await UI.postJSON('/api/admin/security/events/' + event.event_id + '/ack', {});
                        if (!response.success) throw new Error(response.error);
                        refresh();
                    } catch (error) { UI.toast('Kejadian gagal diperbarui.', 'danger'); }
                    finally { action.disabled = false; }
                });
                body.appendChild(h('tr', null, h('td', { text: title }), h('td', { class: 'num', text: date(event.started_at) }),
                    h('td', null, photo), h('td', { text: resolved }), h('td', null, action)));
            });
            (result.alarms || []).filter(function (alarm) { return !seen[alarm.alarm_id]; }).forEach(function (alarm) {
                body.appendChild(h('tr', null,
                    h('td', { text: 'Diambil tanpa izin · ' + alarm.tool_name }), h('td', { text: alarmDate(alarm.started_at) }),
                    h('td', { text: 'Belum ada dokumentasi foto' }),
                    h('td', { text: markerState(alarm) }), h('td', { text: '—' })));
            });
            if (!body.children.length) body.appendChild(h('tr', null, h('td', { colspan: '5', class: 'empty', text: 'Belum ada kejadian keamanan.' })));
        } catch (error) {
            const message = document.getElementById('security-error');
            message.textContent = 'Data keamanan gagal dimuat. Periksa koneksi atau masuk kembali sebagai admin.';
            message.hidden = false;
        }
    }
    refresh();
    setInterval(refresh, 5000);
})();
