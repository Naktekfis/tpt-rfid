/*
 * /admin/analytics: one fetch of /api/admin/analytics for a WIB date range, rendered twice:
 * .an-d (station/PC: stats, tables, rank lists) and .an-m (phone: KPI grid, two-line rows).
 * CSS shows one of the two. "Unduh laporan PDF" = window.print(); print CSS shows both tabs.
 */
(function () {
    'use strict';

    const UI = window.UI;
    const h = UI.h;
    const $ = function (id) { return document.getElementById(id); };
    const NB = '\u00a0';
    const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
    const DAYS = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat'];
    let version = 0;

    // ---------- formatting ----------
    function wibDate(daysAgo) {
        return new Date(Date.now() + 7 * 3600 * 1000 - (daysAgo || 0) * 86400 * 1000).toISOString().slice(0, 10);
    }
    function day(iso, year) {  // "2026-12-09[T..]" -> "9 Des" / "9 Des 2026"
        const p = iso.slice(0, 10).split('-');
        return +p[2] + ' ' + MONTHS[+p[1] - 1] + (year ? ' ' + p[0] : '');
    }
    function dur(sec) {
        if (sec === null || sec === undefined) return '–';
        const m = Math.round(sec / 60);
        const d = Math.floor(m / 1440), hh = Math.floor((m % 1440) / 60), mm = m % 60;
        if (d) return d + NB + 'hari' + NB + hh + NB + 'j';
        return hh + NB + 'j' + NB + String(mm).padStart(2, '0') + NB + 'm';
    }
    function pct(a, b) { return b ? Math.round(a / b * 100) : 0; }
    function hour(x) { return String(x).padStart(2, '0') + '.00'; }

    // ---------- shared pieces ----------
    function bar(p, warn, cls) {
        cls = cls || 'abar';
        return h('span', { class: cls + (warn ? ' ' + cls + '--warn' : '') }, h('span', { style: 'width: ' + p + '%' }));
    }
    function hint(text) { return h('p', { class: 'field__hint', text: text }); }
    function foot(text) { return h('p', { class: 'm-foot', text: text }); }
    function none(phone) { return phone ? foot('Belum ada data pada periode ini.') : hint('Belum ada data pada periode ini.'); }

    let secId = 0;
    function sec(title, meta, body, headCls) {
        const id = 'an-s' + (++secId);
        return h('section', { class: 'section', 'aria-labelledby': id },
            h('div', { class: 'section-head' + (headCls || '') }, h('h2', { id: id, text: title }),
                meta ? h('span', { class: 'section-head__meta', text: meta }) : null),
            ...body);
    }
    function msec(title, meta, body) {
        const id = 'an-s' + (++secId);
        return h('section', { class: 'm-sec', 'aria-labelledby': id },
            h('div', { class: 'm-h' }, h('h2', { id: id, text: title }), meta ? h('span', { class: 'm-h__meta', text: meta }) : null),
            ...body);
    }
    function grid() { return h('div', { class: 'agrid' }, ...arguments); }
    function table(heads, rows) {
        return h('table', { class: 'table' },
            h('thead', null, h('tr', null, ...heads.map(function (c) {
                return h('th', { scope: 'col', style: c[1] ? 'width: ' + c[1] : null, text: c[0] });
            }))),
            h('tbody', null, ...rows));
    }
    function td(text, cls) { return h('td', { class: cls || null, text: String(text) }); }
    function nameCell(name, sub, subNum) {
        return h('td', null, h('strong', { text: name }), sub ? h('span', { class: 'sub' + (subNum ? ' num' : ''), text: sub }) : null);
    }
    function rankList(items, plain) {  // items: {name, sub, p, val, warn}
        return h('ol', { class: 'arank' + (plain ? ' arank--plain' : '') }, ...items.map(function (i) {
            return h('li', null,
                h('span', null, h('strong', { text: i.name }), i.sub ? h('span', { class: 'sub', text: i.sub }) : null),
                plain ? null : bar(i.p, i.warn),
                h('span', { class: 'num', text: String(i.val) }));
        }));
    }
    function mrow(name, meta, val, p, warn, valSub) {
        return h('li', { class: 'm-row' },
            h('span', { class: 'm-row__main' }, h('span', { class: 'm-row__name', text: name }),
                meta ? h('span', { class: 'm-row__meta', text: meta }) : null),
            h('span', { class: 'm-row__val num' }, String(val), valSub ? h('span', { class: 'm-row__vs', text: valSub }) : null),
            p === undefined || p === null ? null : bar(p, warn, 'm-bar'));
    }
    function mlist(rows) { return h('ul', { class: 'm-list' }, ...rows); }

    function kpis(items) {  // {num, label, delta, cls ('up'|'warn'), on}
        const d = h('div', { class: 'stats', 'aria-label': 'Ringkasan periode' }, ...items.map(function (k) {
            return h('div', { class: 'stat' + (k.on ? ' stat--on stat--warn' : '') },
                h('span', { class: 'stat__num num', text: k.num }), h('span', { class: 'stat__label', text: k.label }),
                k.delta ? h('span', { class: 'stat__delta' + (k.cls ? ' stat__delta--' + k.cls : ''), text: k.delta }) : null);
        }));
        const m = h('div', { class: 'm-kpis', 'aria-label': 'Ringkasan periode' }, ...items.map(function (k) {
            return h('div', { class: 'm-kpi' },
                h('span', { class: 'm-kpi__n num' + (k.on ? ' m-kpi__n--warn' : ''), text: k.num }),
                h('span', { class: 'm-kpi__l', text: k.label }),
                k.delta ? h('span', { class: 'm-kpi__d' + (k.cls ? ' m-kpi__d--' + k.cls : ''), text: k.delta }) : null);
        }));
        return [d, m];
    }

    function delta(cur, prev, unit) {  // "↑ 18% dari periode lalu" / "↓ 3 poin …"
        if (prev === null || prev === undefined || cur === null) return null;
        let diff;
        if (unit === 'poin') diff = cur - prev;
        else if (prev === 0) return null;
        else diff = Math.round((cur - prev) / prev * 100);
        if (!diff) return { text: 'sama dengan periode lalu' };
        return { text: (diff > 0 ? '↑ ' : '↓ ') + Math.abs(diff) + (unit === 'poin' ? ' poin' : '%') + ' dari periode lalu', cls: diff > 0 ? 'up' : null };
    }

    // ---------- charts ----------
    function heatGrid(heat, open, step) {
        let max = 0, peak = null;
        heat.forEach(function (row, d) {
            row.forEach(function (v, i) { if (v > max) { max = v; peak = [d, i]; } });
        });
        const cells = [h('span')];
        heat[0].forEach(function (_, i) {
            cells.push(h('span', { class: 'heat__h num', text: i % step === 0 ? String(open + i).padStart(2, '0') : '' }));
        });
        heat.forEach(function (row, d) {
            cells.push(h('span', { class: 'heat__d', text: DAYS[d].slice(0, 3) }));
            row.forEach(function (v, i) {
                const lvl = v ? Math.ceil(v / max * 4) : 0;
                cells.push(h('span', { class: 'heat__c' + (lvl ? ' l' + lvl : ''), title: DAYS[d] + ' ' + hour(open + i) + ': ' + v + ' pinjam' }));
            });
        });
        const peakText = peak ? 'Puncak: ' + DAYS[peak[0]] + ' ' + hour(open + peak[1]) + '–' + hour(open + peak[1] + 1) + '.' : 'Belum ada peminjaman pada jam buka.';
        const legend = h('div', { class: 'heat-legend' }, h('span', { text: 'Sepi' }),
            h('span', { class: 'heat__c' }), h('span', { class: 'heat__c l1' }), h('span', { class: 'heat__c l2' }),
            h('span', { class: 'heat__c l3' }), h('span', { class: 'heat__c l4' }), h('span', { text: 'Ramai' }));
        return { grid: h('div', { class: 'heat', role: 'img', 'aria-label': 'Peminjaman per hari dan jam. ' + peakText }, ...cells), legend: legend, peak: peakText };
    }

    function trend(weeks, sparse) {
        const max = Math.max(1, ...weeks.map(function (w) { return w.loans; }));
        const last = weeks.length - 1;
        return [
            h('div', { class: 'trend', role: 'img', 'aria-label': 'Peminjaman per minggu: ' + weeks.map(function (w) { return w.loans; }).join(', ') },
                ...weeks.map(function (w, i) {
                    return h('div', { class: 'trend__w' }, h('b', { class: 'num', text: !sparse || i === last ? String(w.loans) : '' }),
                        h('i', { style: 'height: ' + pct(w.loans, max) + '%' }));
                })),
            h('div', { class: 'trend-x' }, ...weeks.map(function (w, i) {
                return h('span', { text: !sparse || i % 2 === 1 ? day(w.week) : '' });
            })),
        ];
    }

    // ---------- tab Alat ----------
    function alarmMeta(u) {
        const parts = [];
        if (u.returned) parts.push(u.returned + ' kembali sendiri');
        if (u.late_identify) parts.push(u.late_identify + ' diakui mahasiswa');
        if (u.admin) parts.push(u.admin + ' ditutup admin');
        if (u.open) parts.push(u.open + ' masih aktif');
        return parts;
    }

    function renderAlat(a, period) {
        const k = a.kpi;
        const dl = delta(k.loans, k.loans_prev);
        const items = [
            { num: String(k.loans), label: 'Peminjaman', delta: dl && dl.text, cls: dl && dl.cls },
            { num: k.out_now + ' / ' + k.units, label: 'Unit sedang dipinjam' },
            { num: String(k.empty), label: 'Kali habis di rak', delta: k.empty_worst ? k.empty_worst.name + ' ' + k.empty_worst.empty + ' kali' : null, cls: 'warn', on: k.empty > 0 },
            { num: String(k.alarms), label: 'Alarm alat', delta: k.alarms_open ? k.alarms_open + ' belum selesai' : null, cls: k.alarms_open ? 'warn' : null },
        ];
        const ks = kpis(items);
        const open = period.open_hours[0], close = period.open_hours[1];
        const usageHint = 'Pemakaian = bagian jam buka lab (Senin–Jumat ' + hour(open) + '–' + hour(close) + ') saat unit sedang di luar rak. Habis di rak = berapa kali tidak ada unit tersisa.';
        const maxTop = Math.max(1, ...a.top_units.concat(a.rare_units).map(function (u) { return u.loans; }));
        const rareSub = function (u) { return u.last ? 'terakhir ' + day(u.last) : 'belum pernah dipinjam'; };

        // Desktop
        const d = $('d-alat');
        d.textContent = '';
        d.appendChild(ks[0]);
        if (a.notes.length) {
            d.appendChild(h('section', { class: 'anote', 'aria-labelledby': 'note-alat' },
                h('h2', { id: 'note-alat', text: 'Perlu perhatian' }),
                h('ul', null, ...a.notes.map(function (n) { return h('li', null, h('strong', { text: n.name }), ' ' + n.text); }))));
        }
        d.appendChild(sec('Pemakaian per jenis', 'urut dari pemakaian tertinggi', [hint(usageHint),
            table([['Jenis'], ['Dipinjam'], ['Pemakaian', '26%'], ['Habis di rak'], ['Rata-rata lama'], ['Telat']],
                a.types.map(function (t) {
                    if (!t.units) {
                        return h('tr', null, nameCell(t.name, '0 unit'), td(t.loans ? t.loans + ' kali' : '-', 'num'),
                            h('td', null, h('span', { class: 'sub', text: 'Belum ada unit' })), td(''), td(''), td(''));
                    }
                    return h('tr', null, nameCell(t.name, t.units + ' unit'), td(t.loans + ' kali', 'num'),
                        h('td', null, h('span', { class: 'abar-cell' }, bar(t.usage, t.usage >= 70), h('span', { class: 'num', text: t.usage + '%' }))),
                        td(t.empty + '×', 'num' + (t.empty >= 5 ? ' status status--warn' : '')), td(dur(t.avg_seconds), 'num'), td(t.late, 'num'));
                }))]));
        const heatD = heatGrid(a.heat, open, 1);
        d.appendChild(grid(
            sec('Waktu ramai', 'peminjaman per jam · WIB', [heatD.grid, heatD.legend, hint(heatD.peak)]),
            sec('Tren mingguan', a.trend.length + ' minggu terakhir', trend(a.trend, false))));
        d.appendChild(grid(
            sec('Unit paling sering dipinjam', 'kali pinjam', [a.top_units.length ? rankList(a.top_units.map(function (u) {
                return { name: u.name, p: pct(u.loans, maxTop), val: u.loans };
            })) : none()]),
            sec('Unit paling jarang dipinjam', 'kali pinjam', [rankList(a.rare_units.map(function (u) {
                return { name: u.name, sub: rareSub(u), p: pct(u.loans, maxTop), val: u.loans };
            })), hint('Unit yang tidak pernah dipinjam dalam periode ini juga muncul di sini.')])));
        d.appendChild(sec('Alarm per unit', 'dalam periode ini', [a.alarm_units.length ? table(
            [['Unit'], ['Alarm'], ['Kembali sendiri'], ['Diakui mahasiswa'], ['Ditutup admin'], ['Terakhir']],
            a.alarm_units.map(function (u) {
                return h('tr', null, nameCell(u.name, u.open ? u.open + ' masih aktif' : ''), td(u.alarms, 'num'), td(u.returned, 'num'),
                    td(u.late_identify, 'num'), td(u.admin, 'num'), td(UI.formatWibDate(u.last), 'num'));
            })) : hint('Tidak ada alarm pada periode ini.'),
        hint('Kembali sendiri = alat terbaca lagi di rak. Diakui mahasiswa = mahasiswa menempelkan kartu setelah alarm, lalu peminjaman dicatat.')], ' section-head--danger'));

        // Phone
        const m = $('m-alat');
        m.textContent = '';
        m.appendChild(ks[1]);
        if (a.notes.length) {
            m.appendChild(h('section', { class: 'm-sec m-note', 'aria-labelledby': 'm-note' },
                h('h2', { id: 'm-note', class: 'm-note__h', text: 'Perlu perhatian' }),
                h('ul', null, ...a.notes.map(function (n) {
                    return h('li', null, h('span', { class: 'm-note__dot', 'aria-hidden': 'true' }), h('span', null, h('strong', { text: n.name }), ' ' + n.text));
                }))));
        }
        m.appendChild(msec('Pemakaian per jenis', 'jam di luar rak', [mlist(a.types.map(function (t) {
            if (!t.units) return mrow(t.name, 'Belum ada unit', '–');
            return mrow(t.name, t.units + ' unit · ' + t.loans + ' kali · habis ' + t.empty + '× · telat ' + t.late, t.usage + '%', t.usage, t.usage >= 70, dur(t.avg_seconds));
        })), foot(usageHint.split('. Habis')[0] + '. Angka kecil di kanan = rata-rata lama pinjam.')]));
        const heatM = heatGrid(a.heat, open, 2);
        m.appendChild(msec('Waktu ramai', 'WIB', [heatM.grid, heatM.legend, foot(heatM.peak)]));
        m.appendChild(msec('Tren mingguan', a.trend.length + ' minggu', trend(a.trend, true)));
        m.appendChild(msec('Paling sering dipinjam', 'kali', [a.top_units.length ? mlist(a.top_units.map(function (u) {
            return mrow(u.name, '', u.loans, pct(u.loans, maxTop));
        })) : none(true)]));
        m.appendChild(msec('Paling jarang dipinjam', 'kali', [mlist(a.rare_units.map(function (u) {
            return mrow(u.name, rareSub(u), u.loans, pct(u.loans, maxTop));
        }))]));
        m.appendChild(msec('Alarm per unit', '', [a.alarm_units.length ? mlist(a.alarm_units.map(function (u) {
            return mrow(u.name, alarmMeta(u).concat('terakhir ' + day(u.last)).join(' · '), u.alarms);
        })) : foot('Tidak ada alarm pada periode ini.')]));
    }

    // ---------- tab Peminjam ----------
    function renderPeminjam(p) {
        const k = p.kpi;
        const dt = delta(k.on_time, k.on_time_prev, 'poin');
        const ks = kpis([
            { num: String(k.active), label: 'Peminjam aktif', delta: 'dari ' + k.roster + ' di Daftar NIM' },
            { num: String(k.new), label: 'Peminjam baru', delta: 'pertama kali pinjam' },
            { num: k.on_time === null ? '–' : k.on_time + '%', label: 'Kembali tepat waktu', delta: dt && dt.text, cls: dt && dt.cls },
            { num: dur(k.avg_seconds), label: 'Rata-rata lama', delta: 'per pinjam · batas ' + p.loan_days + ' hari' },
        ]);
        const maxTop = Math.max(1, ...p.top.map(function (s) { return s.loans; }));
        const angkatanHint = 'Angkatan dibaca dari NIM: 13323018 → 2023. Dihitung dari mahasiswa di Daftar NIM yang meminjam pada periode ini.';
        const longVal = function (s) { return dur(s.seconds) + (s.open ? ' (belum kembali)' : ''); };
        const year = function (nim) { return nim ? '20' + nim.slice(3, 5) : '–'; };

        const d = $('d-peminjam');
        d.textContent = '';
        d.appendChild(ks[0]);
        d.appendChild(grid(
            sec('Peminjam teraktif', 'kali pinjam', [p.top.length ? rankList(p.top.map(function (s) {
                return { name: s.name, sub: s.nim, p: pct(s.loans, maxTop), val: s.loans };
            })) : none()]),
            sec('Paling sering terlambat', 'telat dari total pinjam', [p.late.length ? rankList(p.late.map(function (s) {
                return { name: s.name, sub: s.nim, p: pct(s.late, s.loans), val: s.late + ' dari ' + s.loans, warn: true };
            })) : hint('Tidak ada yang terlambat pada periode ini.'), hint('Hanya terlihat di Mode Admin.')])));
        d.appendChild(grid(
            sec('Keaktifan per angkatan', 'dari Daftar NIM', [p.years.length ? table([['Angkatan'], ['Meminjam', '50%'], ['Mahasiswa']],
                p.years.map(function (y) {
                    const v = pct(y.active, y.students);
                    return h('tr', null, nameCell(y.year), h('td', null, h('span', { class: 'abar-cell' }, bar(v), h('span', { class: 'num', text: v + '%' }))),
                        td(y.active + ' dari ' + y.students, 'num'));
                })) : hint('Daftar NIM masih kosong.'), hint(angkatanHint)]),
            sec('Peminjaman terlama', 'batas ' + p.loan_days + ' hari', [p.longest.length ? rankList(p.longest.map(function (s) {
                return { name: s.name, sub: s.tool, val: longVal(s) };
            }), true) : none()])));
        d.appendChild(sec('Peminjam baru', 'pertama kali pinjam di periode ini', [p.new_list.length ? table(
            [['Mahasiswa'], ['Angkatan'], ['Alat pertama'], ['Tanggal']],
            p.new_list.map(function (s) {
                return h('tr', null, nameCell(s.name, s.nim, true), td(year(s.nim), 'num'), td(s.tool), td(day(s.at), 'num'));
            })) : hint('Tidak ada peminjam baru pada periode ini.')]));

        const m = $('m-peminjam');
        m.textContent = '';
        m.appendChild(ks[1]);
        m.appendChild(msec('Peminjam teraktif', 'kali', [p.top.length ? mlist(p.top.map(function (s) {
            return mrow(s.name, s.nim, s.loans, pct(s.loans, maxTop));
        })) : none(true)]));
        m.appendChild(msec('Paling sering terlambat', 'telat / pinjam', [p.late.length ? mlist(p.late.map(function (s) {
            return mrow(s.name, s.nim, s.late + '/' + s.loans, pct(s.late, s.loans), true);
        })) : foot('Tidak ada yang terlambat pada periode ini.'), foot('Hanya terlihat di Mode Admin.')]));
        m.appendChild(msec('Keaktifan per angkatan', 'meminjam', [mlist(p.years.map(function (y) {
            const v = pct(y.active, y.students);
            return mrow(y.year, y.active + ' dari ' + y.students + ' mahasiswa', v + '%', v);
        })), foot(angkatanHint)]));
        m.appendChild(msec('Peminjaman terlama', 'batas ' + p.loan_days + ' hari', [p.longest.length ? mlist(p.longest.map(function (s) {
            return mrow(s.name, s.tool, longVal(s));
        })) : none(true)]));
        m.appendChild(msec('Peminjam baru', 'pertama kali pinjam', [p.new_list.length ? mlist(p.new_list.map(function (s) {
            return mrow(s.name, year(s.nim) + ' · ' + s.tool, day(s.at));
        })) : foot('Tidak ada peminjam baru pada periode ini.')]));
    }

    // ---------- period, tabs, load ----------
    function setRange(r) {
        $('an-end').value = wibDate(0);
        let start = '';
        if (r === '7' || r === '30') start = wibDate(+r - 1);
        // shortcut: semester = from 1 Aug (ganjil) or 1 Jan (genap); use the academic calendar if it matters.
        else if (r === 'semester') start = wibDate(0).slice(0, 4) + (+wibDate(0).slice(5, 7) >= 8 ? '-08-01' : '-01-01');
        $('an-start').value = start;
        document.querySelectorAll('[data-range]').forEach(function (b) {
            b.setAttribute('aria-pressed', String(b.getAttribute('data-range') === r));
        });
    }

    function showRange(period) {
        const text = day(period.start, period.start.slice(0, 4) !== period.end.slice(0, 4)) + ' – ' + day(period.end, true);
        $('an-range').textContent = text;
        $('an-range-m').textContent = text + (period.compare ? ' · dibanding periode sebelumnya' : '');
        document.querySelectorAll('[data-range-text]').forEach(function (el) { el.textContent = text; });
    }

    async function load() {
        const v = ++version;
        const q = 'end=' + $('an-end').value + ($('an-start').value ? '&start=' + $('an-start').value : '');
        let data;
        try {
            data = await UI.fetchJSON('/api/admin/analytics?' + q);
        } catch (e) {
            data = { success: false, error: 'Server tidak menjawab.' };
        }
        if (v !== version) return;
        if (!data.success) {
            UI.loadNotice('an-error', 'Gagal memuat analitik: ' + (data.error || 'kesalahan server'), load);
            return;
        }
        $('an-error').hidden = true;
        secId = 0;
        showRange(data.period);
        renderAlat(data.alat, data.period);
        renderPeminjam(data.peminjam);
    }

    function selectTab(name) {
        ['alat', 'peminjam'].forEach(function (t) {
            $('tab-' + t).setAttribute('aria-selected', String(t === name));
            $('panel-' + t).hidden = t !== name;
        });
    }

    document.querySelectorAll('.atabs [role="tab"]').forEach(function (a) {
        a.addEventListener('click', function (e) {
            e.preventDefault();
            const name = a.id.slice(4);
            selectTab(name);
            history.replaceState(null, '', '#' + name);
        });
    });
    document.querySelectorAll('[data-range]').forEach(function (b) {
        b.addEventListener('click', function () {
            setRange(b.getAttribute('data-range'));
            load();
        });
    });
    $('an-form').addEventListener('submit', function (e) {
        e.preventDefault();
        if ($('an-start').value && $('an-start').value > $('an-end').value) {
            UI.toast('Tanggal "Dari" harus sebelum "Sampai".', 'danger');
            return;
        }
        document.querySelectorAll('[data-range]').forEach(function (b) { b.setAttribute('aria-pressed', 'false'); });
        load();
    });
    $('an-dates-toggle').addEventListener('click', function () {
        const open = $('an-form').classList.toggle('is-open');
        this.setAttribute('aria-expanded', String(open));
    });
    // The Android app's WebView has no print dialog: hide the button there.
    const canPrint = !(window.TptNative && typeof window.TptNative.postMessage === 'function');
    document.querySelectorAll('[data-print]').forEach(function (b) {
        if (!canPrint) { b.closest('section').hidden = true; return; }
        b.addEventListener('click', function () { window.print(); });
    });

    selectTab(location.hash === '#peminjam' ? 'peminjam' : 'alat');
    setRange('30');
    load();
})();
