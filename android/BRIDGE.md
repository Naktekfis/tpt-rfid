# Native NFC bridge — protocol v1

The Android app injects `window.TptNative` (AndroidX `WebViewCompat.addWebMessageListener`)
only into main-frame documents whose origin is exactly `tpt.appOrigin`. Cloudflare Access
pages, other origins and iframes never get it; the native side also re-checks origin and
main frame on every message and drops anything else without a reply.
Pages use it through `static/js/nfc-adapter.js` (`window.TptNfc`), not directly.

Messages are JSON strings, at most 4096 characters, sent with `TptNative.postMessage(str)`;
replies arrive as `message` events on `TptNative` (`event.data` is a JSON string).

## Request

```json
{"v":1,"id":"r3","method":"nfc.scan","params":{"timeoutMs":30000}}
```

- `v`: must be `1`. `id`: 1–64 chars `[A-Za-z0-9_-]`. `params`: object (optional, default `{}`).

| method | params | result |
|---|---|---|
| `bridge.info` | – | `{"version":1,"methods":[...]}` |
| `nfc.isAvailable` | – | `{"available":bool}` (phone has NFC hardware) |
| `nfc.isEnabled` | – | `{"enabled":bool}` (NFC switched on) |
| `nfc.scan` | `timeoutMs` int 1000–120000, default 30000 | `{"uid":"04:A1:B2:C3:D4:E5:06","technologies":["android.nfc.tech.NfcA", ...]}` |
| `nfc.cancel` | `requestId`: the scan's id | `{"cancelled":bool}`; the scan itself also ends with `CANCELLED` |

## Reply

```json
{"v":1,"id":"r3","ok":true,"result":{...}}
{"v":1,"id":"r3","ok":false,"error":{"code":"NFC_DISABLED","message":"NFC is disabled"}}
```

`id` is `null` only when the request was too malformed to read one.

Error codes: `UNSUPPORTED`, `NFC_DISABLED`, `BUSY`, `TIMEOUT`, `CANCELLED`, `INVALID_REQUEST`,
`INVALID_UID`, `INTERNAL_ERROR`. Unknown methods fail with `INVALID_REQUEST`.

## Rules

- One scan at a time; a second `nfc.scan` (any id) gets `BUSY`. Each scan gets exactly one terminal reply.
- The reader runs only during a scan, with the app in the foreground (reader mode, NFC-A/B,
  NDEF check skipped). It stops on success, timeout, cancel and when the app is paused
  (reply `CANCELLED`); on navigation, reload or render-process loss it stops with no reply
  (the requesting document is gone). After resume the page must start a new scan.
- `uid`: `Tag.getId()` bytes in tag order, uppercase hex, colon separated, like Web NFC
  `serialNumber`. Only 4, 7 or 10 bytes (what `normalize_uid()` accepts); other lengths → `INVALID_UID`.
- The UID is not proof of a genuine KTM, and `technologies` is diagnostic only. The page posts
  the UID to the existing `/api/admin/nfc/phone-capture` with the WebView's own cookies and CSRF;
  the server validates it as for Web NFC; the first station tap still learns the chip profile.
- Nothing else is exposed: no network, cookies, files, APDU, NDEF, writes or code evaluation.
  The app never logs UIDs.

## Compatibility

A web deploy can change pages freely as long as it keeps speaking v1. A breaking change needs
`v: 2` on both sides and an APK update; the adapter should keep v1 working until old APKs are gone.
