// Synthetic station transitions: no app, student data, or hardware.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { test } = require('node:test');

test('station session, summary, and phone screens close static QR popups without throwing', async () => {
    const nodes = new Map();
    const timers = new Map();
    let nextTimer = 0;
    const node = id => {
        if (!nodes.has(id)) nodes.set(id, {
            open: false, style: {}, listeners: {}, children: [],
            classList: { toggle() {} },
            addEventListener(event, fn) { this.listeners[event] = fn; },
            setAttribute() {}, removeAttribute() {}, querySelectorAll() { return []; },
            appendChild(child) { this.children.push(child); },
            showModal() { this.open = true; }, close() { this.open = false; },
        });
        return nodes.get(id);
    };
    const window = { location: { search: '' }, UI: {
        h: () => ({}), fetchJSON: async () => ({ success: false }),
    } };
    const source = fs.readFileSync('static/js/station.js', 'utf8');
    vm.runInNewContext(source.replace(/\}\)\(\);\s*$/, 'window.stationTest = { render, initStaticQrPopup }; })();'), {
        window, document: { getElementById: node, querySelectorAll: () => [], addEventListener() {} },
        Intl, Date, URLSearchParams, performance,
        setTimeout(fn, ms) { timers.set(++nextTimer, { fn, ms }); return nextTimer; },
        clearTimeout(id) { timers.delete(id); },
    });
    const { render, initStaticQrPopup } = window.stationTest;
    ['form', 'guidebook'].forEach(initStaticQrPopup);
    for (const state of ['idle', 'unknown_card', 'session', 'summary', 'qr_login', 'qr_expired', 'phone_unlinked']) {
        ['form', 'guidebook'].forEach(name => node(name + '-open').listeners.click());
        assert.equal([...timers.values()].filter(t => t.ms === 120000).length, 2);
        render({ state, borrowed: [], alarms: [], summary_ends_in: 3 });
        const home = state === 'idle' || state === 'unknown_card';
        for (const name of ['form', 'guidebook']) assert.equal(node(name + '-pop').open, home, state);
        assert.equal([...timers.values()].filter(t => t.ms === 120000).length, home ? 2 : 0);
        ['form', 'guidebook'].forEach(name => node(name + '-close').listeners.click());
        await new Promise(resolve => setImmediate(resolve));
    }
});
