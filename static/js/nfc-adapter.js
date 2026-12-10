/* TptNfc: one card read for the admin pages. Inside the Android app it uses
 * the native bridge (window.TptNative, protocol v1, android/BRIDGE.md);
 * elsewhere Web NFC (NDEFReader). It returns only the card serial
 * ("04:A1:B2:C3"); the page sends it to the same server API as before.
 * Errors carry the DOMException names register.js already handles. */
(function (root) {
    'use strict';
    const V = 1;
    const ERROR_NAMES = {
        UNSUPPORTED: 'NotSupportedError', NFC_DISABLED: 'NotReadableError',
        CANCELLED: 'AbortError', TIMEOUT: 'AbortError', BUSY: 'InvalidStateError',
    };
    const UID = /^[0-9A-F]{2}(:[0-9A-F]{2}){3,9}$/;
    let seq = 0;
    let listening = false;
    const pending = {};  // request id -> function(message)

    function bridge() {
        const b = root.TptNative;
        return b && typeof b.postMessage === 'function' ? b : null;
    }
    function failure(name, message, code) {
        const e = new Error(message || name);
        e.name = name;
        if (code) e.code = code;
        return e;
    }
    // One receiver for every reply; replies are matched by request id.
    function listen(b) {
        if (listening) return;
        listening = true;
        b.addEventListener('message', function (ev) {
            let msg;
            try { msg = JSON.parse(ev.data); } catch (e) { return; }
            if (!msg || msg.v !== V || typeof msg.id !== 'string' || !pending[msg.id]) return;
            const done = pending[msg.id];
            delete pending[msg.id];
            done(msg);
        });
    }
    function send(method, params, onReply) {
        const b = bridge();
        const id = 'r' + (++seq);
        listen(b);
        pending[id] = onReply;
        b.postMessage(JSON.stringify({ v: V, id: id, method: method, params: params || {} }));
        return id;
    }
    function call(method, params) {
        return new Promise(function (resolve, reject) {
            send(method, params, function (msg) {
                if (msg.ok) resolve(msg.result || {});
                else reject(failure(ERROR_NAMES[msg.error && msg.error.code] || 'Error', msg.error && msg.error.message, msg.error && msg.error.code));
            });
        });
    }

    // Native: {uid, technologies}. Settles exactly once: on the reply, on abort, or on a local deadline
    // (in case the app never answers, e.g. the page was left).
    function readNative(opts) {
        opts = opts || {};
        const timeoutMs = Math.min(Math.max(opts.timeoutMs || 30000, 1000), 120000);
        const signal = opts.signal;
        return new Promise(function (resolve, reject) {
            if (signal && signal.aborted) { reject(failure('AbortError')); return; }
            let settled = false;
            let id = null;
            let deadline = null;
            function settle(fn, value) {
                if (settled) return;
                settled = true;
                clearTimeout(deadline);
                if (signal) signal.removeEventListener('abort', onAbort);
                delete pending[id];
                fn(value);
            }
            function onAbort() {
                if (settled) return;
                send('nfc.cancel', { requestId: id }, function () { /* the scan's own CANCELLED reply is ignored */ });
                settle(reject, failure('AbortError'));
            }
            id = send('nfc.scan', { timeoutMs: timeoutMs }, function (msg) {
                if (!msg.ok) {
                    const code = msg.error && msg.error.code;
                    settle(reject, failure(ERROR_NAMES[code] || 'Error', msg.error && msg.error.message, code));
                } else if (!msg.result || typeof msg.result.uid !== 'string' || !UID.test(msg.result.uid)) {
                    settle(reject, failure('Error', 'Invalid UID', 'INVALID_UID'));
                } else {
                    settle(resolve, { uid: msg.result.uid, technologies: msg.result.technologies || [] });
                }
            });
            deadline = setTimeout(function () { onAbort(); }, timeoutMs + 5000);
            if (signal) signal.addEventListener('abort', onAbort);
        });
    }

    // Web NFC: the first reading's serialNumber. The scan stops once this settles.
    function readWeb(opts) {
        opts = opts || {};
        const ctl = new AbortController();
        const outer = opts.signal;
        const stop = function () { ctl.abort(); };
        if (outer) {
            if (outer.aborted) return Promise.reject(failure('AbortError'));
            outer.addEventListener('abort', stop);
        }
        const deadline = opts.timeoutMs ? setTimeout(stop, opts.timeoutMs) : null;
        return new Promise(function (resolve, reject) {
            const reader = new root.NDEFReader();
            reader.onreading = function (e) { resolve(e.serialNumber); };
            reader.onreadingerror = function () { if (opts.onReadingError) opts.onReadingError(); };
            ctl.signal.addEventListener('abort', function () { reject(failure('AbortError')); });
            reader.scan({ signal: ctl.signal }).catch(reject);
        }).finally(function () {
            clearTimeout(deadline);
            if (outer) outer.removeEventListener('abort', stop);
            ctl.abort();
        });
    }

    root.TptNfc = {
        /** Synchronous: is there any NFC provider to offer a button for? */
        isAvailable: function () { return !!bridge() || 'NDEFReader' in root; },
        /** True inside the Android app with the native bridge. */
        isNative: function () { return !!bridge(); },
        /** Async: actual state. enabled is null when the browser cannot tell (Web NFC). */
        state: async function () {
            if (!bridge()) return { provider: 'NDEFReader' in root ? 'webnfc' : null, available: 'NDEFReader' in root, enabled: null };
            const a = await call('nfc.isAvailable');
            const e = await call('nfc.isEnabled');
            return { provider: 'native', available: !!a.available, enabled: !!e.enabled };
        },
        /** One read: resolves the card serial ("04:A1:..") or rejects (AbortError on cancel/timeout). */
        readOnce: function (opts) {
            return bridge() ? readNative(opts).then(function (r) { return r.uid; }) : readWeb(opts);
        },
        /** Native only: {uid, technologies} for diagnostics. Technologies do not prove the card is a genuine KTM. */
        readNative: readNative,
        /** {uid, technologies}: technologies is null with Web NFC, which does not report them. */
        read: function (opts) {
            return bridge() ? readNative(opts)
                : readWeb(opts).then(function (uid) { return { uid: uid, technologies: null }; });
        },
    };
})(typeof window !== 'undefined' ? window : globalThis);
