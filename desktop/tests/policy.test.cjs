'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { PROD: cfg, classify, canDownload, canUse, safeFilename } = require('../src/policy.cjs');

const O = cfg.ORIGIN;
const TEAM = cfg.AUTH_ORIGINS[0];

test('admin pages and auth flow are allowed', () => {
  assert.equal(classify(O + '/admin', cfg), 'admin');
  assert.equal(classify(O + '/admin/history?x=1#top', cfg), 'admin');
  assert.equal(classify(O + '/cdn-cgi/access/logout', cfg), 'auth');
  assert.equal(classify(TEAM + '/cdn-cgi/access/login/admin.labfabrikasi-itb.my.id?kid=a', cfg), 'auth');
});

test('station, root and legacy pages are blocked', () => {
  for (const p of ['/', '/station', '/scan', '/monitor', '/register', '/daftar', '/debug/presence', '/administrator', '/api/admin/tools', '/static/x.js']) {
    assert.equal(classify(O + p, cfg), 'deny', p);
  }
});

test('lookalike hosts, schemes, ports, userinfo and odd encodings are blocked', () => {
  for (const u of [
    'https://admin.labfabrikasi-itb.my.id.evil.example/admin',
    'https://evil.example/admin.labfabrikasi-itb.my.id/admin',
    'https://admin.evil.example/admin',
    'http://admin.labfabrikasi-itb.my.id/admin',
    'https://admin.labfabrikasi-itb.my.id:8443/admin',
    'https://user:pw@admin.labfabrikasi-itb.my.id/admin',
    'https://admin.labfabrikasi-itb.my.id/admin/..%2fstation',
    'https://admin.labfabrikasi-itb.my.id/admin%2F..',
    'https://admin.labfabrikasi-itb.my.id\\admin',
    'https://other-team.cloudflareaccess.com/cdn-cgi/access/login',
    'http://icy-meadow-7670.cloudflareaccess.com/',
    'file:///etc/passwd', 'data:text/html,hi', 'javascript:alert(1)', 'blob:' + O + '/abc', 'tptrfid://x', 'not a url', '',
  ]) assert.equal(classify(u, cfg), 'deny', u);
});

test('dot segments are normalised before the check', () => {
  assert.equal(classify(O + '/admin/../station', cfg), 'deny');
  assert.equal(classify(O + '/x/../admin', cfg), 'admin');
});

test('downloads: page blobs and /api/admin files from admin pages only', () => {
  const page = O + '/admin/history';
  assert.ok(canDownload('blob:' + O + '/1b2c', page, cfg));
  assert.ok(canDownload(O + '/api/admin/uhf-recording/sessions/a.jsonl', O + '/admin/uhf-recording', cfg));
  assert.ok(!canDownload('blob:https://evil.example/1b2c', page, cfg));
  assert.ok(!canDownload('blob:' + O + '/1b2c', TEAM + '/cdn-cgi/access/login', cfg));
  assert.ok(!canDownload('https://evil.example/a.exe', page, cfg));
  assert.ok(!canDownload(O + '/static/x.exe', page, cfg));
});

test('permissions: camera video-only on listed pages, serial on input_tool, rest denied', () => {
  const base = { origin: O, isMainFrame: true };
  assert.ok(canUse({ ...base, permission: 'media', pageUrl: O + '/admin/login', mediaTypes: ['video'] }, cfg));
  assert.ok(!canUse({ ...base, permission: 'media', pageUrl: O + '/admin/login', mediaTypes: ['video', 'audio'] }, cfg));
  assert.ok(!canUse({ ...base, permission: 'media', pageUrl: O + '/admin/login', mediaTypes: [] }, cfg));
  assert.ok(!canUse({ ...base, permission: 'media', pageUrl: O + '/admin/history', mediaTypes: ['video'] }, cfg));
  assert.ok(canUse({ ...base, permission: 'serial', pageUrl: O + '/admin/input_tool' }, cfg));
  assert.ok(!canUse({ ...base, permission: 'serial', pageUrl: O + '/admin' }, cfg));
  assert.ok(!canUse({ ...base, permission: 'serial', pageUrl: O + '/admin/input_tool', isMainFrame: false }, cfg));
  assert.ok(!canUse({ ...base, permission: 'serial', origin: TEAM, pageUrl: O + '/admin/input_tool' }, cfg));
  assert.ok(!canUse({ ...base, permission: 'media', pageUrl: TEAM + '/cdn-cgi/access/login', mediaTypes: ['video'] }, cfg));
  for (const p of ['geolocation', 'notifications', 'display-capture', 'clipboard-read', 'usb', 'hid']) {
    assert.ok(!canUse({ ...base, permission: p, pageUrl: O + '/admin/input_tool', mediaTypes: ['video'] }, cfg), p);
  }
});

test('save-dialog filenames are sanitised', () => {
  assert.equal(safeFilename('rekap_peminjaman.csv'), 'rekap_peminjaman.csv');
  assert.equal(safeFilename('../../etc/passwd'), 'passwd');
  assert.equal(safeFilename('a\\b\\c.xlsx'), 'c.xlsx');
  assert.equal(safeFilename('CON.csv'), '_CON.csv');
  assert.equal(safeFilename('x:y?.jsonl'), 'x_y_.jsonl');
  assert.equal(safeFilename(''), 'unduhan');
});
