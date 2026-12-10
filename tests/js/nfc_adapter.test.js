// static/js/nfc-adapter.js against a fake Android bridge (protocol v1).
// Run: node --test tests/js/nfc_adapter.test.js
const assert = require('node:assert/strict');
const { test, beforeEach } = require('node:test');

// Fake of the object WebViewCompat.addWebMessageListener injects.
function fakeBridge() {
    const sent = [];
    let onMessage = null;
    return {
        sent: sent,
        postMessage: function (s) { sent.push(JSON.parse(s)); },
        addEventListener: function (type, fn) { if (type === 'message') onMessage = fn; },
        reply: function (obj) { onMessage({ data: JSON.stringify(obj) }); },
    };
}

let B;
beforeEach(() => {
    delete require.cache[require.resolve('../../static/js/nfc-adapter.js')];
    B = fakeBridge();
    globalThis.TptNative = B;
    delete globalThis.NDEFReader;
    require('../../static/js/nfc-adapter.js');
});

test('native readOnce sends v1 nfc.scan and resolves the uid', async () => {
    const p = globalThis.TptNfc.readOnce({ timeoutMs: 120000 });
    const req = B.sent[0];
    assert.deepEqual({ v: req.v, method: req.method, params: req.params }, { v: 1, method: 'nfc.scan', params: { timeoutMs: 120000 } });
    B.reply({ v: 1, id: 'other', ok: true, result: { uid: 'FF:FF:FF:FF' } });  // not ours: ignored
    B.reply({ v: 1, id: req.id, ok: true, result: { uid: '04:A1:B2:C3:D4:E5:06', technologies: [] } });
    assert.equal(await p, '04:A1:B2:C3:D4:E5:06');
});

test('native errors map to the DOMException names register.js handles', async () => {
    for (const [code, name] of [['NFC_DISABLED', 'NotReadableError'], ['UNSUPPORTED', 'NotSupportedError'], ['TIMEOUT', 'AbortError'], ['BUSY', 'InvalidStateError']]) {
        const p = globalThis.TptNfc.readOnce({});
        B.reply({ v: 1, id: B.sent[B.sent.length - 1].id, ok: false, error: { code: code, message: 'x' } });
        await assert.rejects(p, (e) => e.name === name && e.code === code);
    }
});

test('a malformed uid from the bridge is refused', async () => {
    const p = globalThis.TptNfc.readOnce({});
    B.reply({ v: 1, id: B.sent[0].id, ok: true, result: { uid: '<img>' } });
    await assert.rejects(p, (e) => e.code === 'INVALID_UID');
});

test('abort cancels the native scan once and ignores the late reply', async () => {
    const ctl = new AbortController();
    const p = globalThis.TptNfc.readOnce({ signal: ctl.signal });
    const scanId = B.sent[0].id;
    ctl.abort();
    await assert.rejects(p, (e) => e.name === 'AbortError');
    assert.equal(B.sent[1].method, 'nfc.cancel');
    assert.equal(B.sent[1].params.requestId, scanId);
    B.reply({ v: 1, id: scanId, ok: true, result: { uid: '04:01:02:03' } });  // too late: no throw, no effect
    assert.equal(B.sent.length, 2);
});

test('feature detection: native, then Web NFC, then none', () => {
    assert.equal(globalThis.TptNfc.isAvailable(), true);
    assert.equal(globalThis.TptNfc.isNative(), true);
    delete globalThis.TptNative;
    assert.equal(globalThis.TptNfc.isAvailable(), false);
    globalThis.NDEFReader = function () {};
    assert.equal(globalThis.TptNfc.isAvailable(), true);
    assert.equal(globalThis.TptNfc.isNative(), false);
});
