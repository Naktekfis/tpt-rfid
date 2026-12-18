/*
 * Student phone pages: /p/<token> (sign in to a station with a passkey) and
 * /t/<token> (create the passkey). Plain browser pages, no admin session; the
 * POSTs are CSRF-exempt and send JSON. Server contract: see routes for
 * /p/<token>/options|verify and /t/<token>/options|register.
 *
 * iOS Safari wants a user gesture for WebAuthn. Login tries on load and falls
 * back to one retry button; link always starts from its single button. The
 * options are fetched ahead so the click can call credentials.* right away.
 */
(function () {
    'use strict';

    const body = document.body;
    const flow = body.getAttribute('data-flow');   // 'login' | 'link'
    const base = (flow === 'login' ? '/p/' : '/t/') + encodeURIComponent(body.getAttribute('data-token'));

    // ---------- base64url <-> bytes ----------

    function toBytes(s) {
        const b64 = String(s).replace(/-/g, '+').replace(/_/g, '/');
        const bin = atob(b64 + '==='.slice((b64.length + 3) % 4));
        const out = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
        return out.buffer;
    }

    function toB64u(buf) {
        if (!buf) return null;
        const bytes = new Uint8Array(buf);
        let bin = '';
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    }

    function descriptors(list) {
        return (list || []).map(function (c) {
            return Object.assign({}, c, { type: c.type || 'public-key', id: toBytes(c.id) });
        });
    }

    // ---------- Screens ----------

    function show(name) {
        document.querySelectorAll('[data-state]').forEach(function (el) {
            el.hidden = el.getAttribute('data-state') !== name;
        });
    }

    function retry(message) {
        const el = document.querySelector('[data-state="ready"] [data-msg]');
        el.textContent = message;
        el.hidden = false;
        const wait = document.querySelector('[data-state="ready"] [data-wait]');
        if (wait) wait.hidden = true;
        const btn = document.getElementById('go');
        btn.textContent = 'Coba lagi';
        btn.disabled = false;
        btn.hidden = false;
        show('ready');
    }

    function fail(code, message) {
        if (code === 'expired' || code === 'busy') show('expired');
        else if (code === 'unlinked' && flow === 'login') show('unlinked');
        else retry(message || 'Belum berhasil. Ketuk Coba lagi.');
    }

    async function post(path, payload) {
        try {
            const res = await fetch(base + path, {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
                body: JSON.stringify(payload || {}),
            });
            return await res.json();
        } catch (e) {
            return { ok: false, error: 'network' };
        }
    }

    // ---------- Options (fetched ahead) ----------

    let options = null;
    let pending = null;

    function prepare() {
        pending = post('/options').then(function (res) {
            if (res && res.challenge) { options = res; return null; }
            return (res && res.error) || 'invalid';
        });
        return pending;
    }

    async function takeOptions() {
        if (!options) {
            const err = await (pending || prepare());
            if (err) return { error: err };
        }
        const o = options;
        options = null;
        return { options: o };
    }

    function requestOptions(o) {
        const pk = { challenge: toBytes(o.challenge), allowCredentials: descriptors(o.allowCredentials) };
        ['rpId', 'timeout', 'userVerification'].forEach(function (k) { if (o[k] !== undefined) pk[k] = o[k]; });
        return pk;
    }

    function creationOptions(o) {
        const pk = Object.assign({}, o, {
            challenge: toBytes(o.challenge),
            user: Object.assign({}, o.user, { id: toBytes(o.user.id) }),
            excludeCredentials: descriptors(o.excludeCredentials),
        });
        return pk;
    }

    // ---------- Sign in (/p/<token>) ----------

    async function signIn() {
        const got = await takeOptions();
        if (got.error) return fail(got.error);
        let cred;
        try {
            cred = await navigator.credentials.get({ publicKey: requestOptions(got.options) });
        } catch (e) {
            prepare();
            return retry('Konfirmasi belum selesai. Ketuk Coba lagi, lalu pilih passkey Orbit.');
        }
        if (!cred) { prepare(); return retry('Konfirmasi belum selesai. Ketuk Coba lagi.'); }
        const r = cred.response;
        const res = await post('/verify', {
            id: cred.id,
            rawId: toB64u(cred.rawId),
            type: cred.type,
            response: {
                clientDataJSON: toB64u(r.clientDataJSON),
                authenticatorData: toB64u(r.authenticatorData),
                signature: toB64u(r.signature),
                userHandle: toB64u(r.userHandle),
            },
        });
        if (res && res.ok) {
            document.querySelectorAll('[data-name]').forEach(function (el) { el.textContent = res.name || ''; });
            show('ok');
            return;
        }
        prepare();
        fail(res && res.error, 'Passkey belum cocok. Ketuk Coba lagi.');
    }

    // ---------- Create the passkey (/t/<token>) ----------

    async function createKey() {
        const got = await takeOptions();
        if (got.error) return fail(got.error);
        let cred;
        try {
            cred = await navigator.credentials.create({ publicKey: creationOptions(got.options) });
        } catch (e) {
            prepare();
            return retry(e && e.name === 'InvalidStateError'
                ? 'HP ini sudah punya passkey Orbit untuk akun Anda.'
                : 'Passkey belum dibuat. Ketuk Coba lagi.');
        }
        if (!cred) { prepare(); return retry('Passkey belum dibuat. Ketuk Coba lagi.'); }
        const r = cred.response;
        const res = await post('/register', {
            id: cred.id,
            rawId: toB64u(cred.rawId),
            type: cred.type,
            response: {
                clientDataJSON: toB64u(r.clientDataJSON),
                attestationObject: toB64u(r.attestationObject),
                transports: r.getTransports ? r.getTransports() : [],
            },
        });
        if (res && res.ok) {
            document.querySelectorAll('[data-name]').forEach(function (el) { el.textContent = res.name || ''; });
            show('ok');
            return;
        }
        prepare();
        fail(res && res.error, 'Passkey belum tersimpan. Ketuk Coba lagi.');
    }

    // ---------- Start ----------

    document.addEventListener('DOMContentLoaded', function () {
        if (!window.PublicKeyCredential || !navigator.credentials) {
            show('unsupported');
            return;
        }
        const run = flow === 'login' ? signIn : createKey;
        const btn = document.getElementById('go');
        btn.addEventListener('click', async function () {
            btn.disabled = true;
            document.querySelector('[data-state="ready"] [data-msg]').hidden = true;
            await run();
            btn.disabled = false;
        });
        prepare();
        if (flow === 'login') {
            btn.hidden = true;   // no button unless the browser refuses the automatic try
            document.querySelector('[data-state="ready"] [data-wait]').hidden = false;
            run();
        }
    });
})();
