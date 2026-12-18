# TPT RFID — Android app (WebView shell + native NFC)

A thin Kotlin app that opens the existing admin site in a WebView and adds one native
capability: reading an NFC card UID for the "Baca dengan HP ini" button. The site stays the
single source of truth (pages, login, CSRF, admin rights, database); nothing of the web
frontend is bundled, so web deploys show up on reload without a new APK. An APK update is
needed only for native code, the bridge protocol ([BRIDGE.md](BRIDGE.md)), origins, branding
or Android platform requirements.

```
MainActivity -> WebView -> HTTPS -> Cloudflare Access (email OTP) -> Flask admin login -> app
      `-- TptNative (app origin, main frame only) -- NfcAdapter reader mode -> UID -> page JS
          -> existing POST /api/admin/nfc/phone-capture (WebView cookies + CSRF)
```

## Configuration (public, not secrets) — `gradle.properties`

| property | value | source |
|---|---|---|
| `tpt.appOrigin` | `https://admin.labfabrikasi-itb.my.id` | `deploy/jetson/README.md` |
| `tpt.accessOrigin` | `https://icy-meadow-7670.cloudflareaccess.com` | the 302 `Location` the app host returns when signed out (checked 2026-12-10) |
| `tpt.startPath` | `/admin` | redirects to `/admin/login` when not signed in |

Override for a test server: `./gradlew assembleDebug -Ptpt.appOrigin=https://test.example`.
Only those two exact HTTPS origins load as pages. If the Access team domain or the identity
provider changes (e.g. a Google/Microsoft login is added), the new origin must be reviewed and
added, or login will be blocked in the app.

## Build

- JDK 17, Android SDK platform 35 + build-tools 35, Gradle 8.11.1 (wrapper), AGP 8.7.3,
  Kotlin 2.0.21, androidx.webkit 1.12.1, androidx.activity 1.9.3. minSdk 26, targetSdk 35.
- `cd android && JAVA_HOME=~/jdk17 ./gradlew testDebugUnitTest assembleDebug lintDebug`
  (needs `local.properties` with `sdk.dir=...` or `ANDROID_HOME`).
- Output: `app/build/outputs/apk/debug/app-debug.apk`. Install: `adb install -r app-debug.apk`.
- Application ID `id.my.labfabrikasiitb.tptrfid`; keep it and the signing key stable, or
  updates will not install over the old app. Bump `versionCode` for every release.
- Release signing is not set up. Keep the keystore and its passwords outside Git (password
  manager / offline backup); `*.jks`, `*.keystore` and `keystore.properties` are gitignored.
  Not on the Play Store; distribute the signed APK internally. Rollback = install the previous
  signed APK (same key; uninstall first if its versionCode is lower).

## What the app does

- WebView: JavaScript + DOM storage on; file/content URL access off; mixed content never;
  Safe Browsing on; default TLS checks (no pinning, no `proceed()` on SSL errors); remote
  debugging only in debug builds; no `addJavascriptInterface`.
- Navigation: top-level pages only on the app origin and the Access origin (exact scheme,
  host, port). Other HTTPS links open in the browser only after a user tap; other schemes are
  blocked. `target=_blank`/`window.open` load in the same WebView under the same rule.
  Subframes are not filtered, but never get the bridge.
- Cookies: first-party only, accepted before the first load, flushed on pause, never read or
  cleared by the app. Session length follows the Access and Flask policies. App data is
  excluded from backup and device transfer (it holds the session cookies).
- Camera (remote face photo, face login/enrolment from the phone): granted only to the app
  origin, video only, after the Android CAMERA permission. File chooser (roster upload, tool
  photo) only on the app origin, through the system picker.
- Back goes back in WebView history; rotation keeps the page; process recreation restores
  WebView state; a main-frame network error shows a small retry view.
- NFC: see [BRIDGE.md](BRIDGE.md). `static/js/nfc-adapter.js` picks the native bridge in the
  app and Web NFC in Chrome; `register.js` keeps its generation checks, errors and the server
  token flow; `/admin/nfc-test` shows UID + technologies from the app (no NDEF).

## Known limitations

- **Downloads** (Riwayat CSV/XLSX export is a `blob:` URL; Perekaman UHF files) show a
  message to use Chrome instead. Adding a handler means passing cookies to a downloader or
  handling blobs in JS; not done.
- Starting a phone read and then cancelling does not clear the server-side phone capture;
  it expires after 120 s and the next read replaces it (`utils/nfc_service.py cancel()`
  covers only the reader capture). Unchanged on purpose: it is auth/capture logic.
- A phone UID is not proof of a genuine KTM (some cards/phones give random UIDs). The station
  still learns and checks the chip profile on the first tap.
- Signing out of Flask (Keluar) does not end the Cloudflare Access session; there is no
  in-app "sign out of Access" yet.

## Verification status

Done on the dev PC (2026-12-10): Gradle build, 13 JVM unit tests (origin checks, bridge
protocol with fake NFC hardware: origin/subframe rejection, malformed input, one scan at a
time, timeout, cancel, pause, navigation, UID format), Android lint (0 errors), Node tests of
the JS adapter against a fake bridge.

**Not yet done — needs a real Android phone (Phase A first):**

1. Install the debug APK; open the app; Cloudflare Access email OTP in the WebView (switch to
   the mail app for the code and come back); Flask admin login; close and reopen the app
   (session kept); let the session expire; Keluar. If Access refuses the embedded WebView,
   stop and use the browser/PWA; do not work around it.
2. Registrasi: "Baca dengan HP ini" with a test card; compare the UID with the station PN532 and
   Chrome Web NFC for the same card; NFC off; cancel; card moved away; repeated taps; app to
   background during a read; rotation; session expiry during a read.
3. Camera pages, roster upload, tool photo; downloads show the message.
4. `/admin/nfc-test` in the app and in Chrome.

No instrumented (`androidTest`) tests: there is no device or emulator on the dev PC.
