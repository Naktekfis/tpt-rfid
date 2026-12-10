// Due-time wording on the Ringkasan loan list (static/js/admin_welcome.js, pure, no DOM).
// Run: node --test tests/js/admin_welcome.test.js
const assert = require('node:assert/strict');
const { test } = require('node:test');
require('../../static/js/admin_welcome.js');
const { dueText } = globalThis.AdminWelcome;

const now = Date.parse('2026-12-10T12:00:00+07:00');

test('future due dates read as time left', () => {
    assert.equal(dueText('2026-12-10T12:30:00', now), 'kembali 30 menit lagi');
    assert.equal(dueText('2026-12-10T15:00:00.123456', now), 'kembali 3 jam lagi');
    assert.equal(dueText('2026-12-12T12:00:00', now), 'kembali 2 hari lagi');
});

test('past due dates read as late, never zero', () => {
    assert.equal(dueText('2026-12-10T10:00:00', now), 'terlambat 2 jam');
    assert.equal(dueText('2026-12-10T12:00:00', now), 'kembali 1 menit lagi');
    assert.equal(dueText('', now), '');
});
