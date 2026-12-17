<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="static/assets/orbit-light.svg">
  <img src="static/assets/orbit.svg" alt="Orbit" width="280">
</picture>

**Rak peminjaman alat pintar untuk workshop Lab Fabrikasi Teknik Fisika ITB**

[Cara kerja](#cara-kerja) · [Memulai](#memulai) · [Deploy](#deploy-ke-jetson) · [Aplikasi admin](#aplikasi-admin) · [Konfigurasi](#konfigurasi) · [Runbook](#runbook)

![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-0A464E)
![Flask 3](https://img.shields.io/badge/flask-3-0A464E)
![Jetson Nano](https://img.shields.io/badge/target-Jetson%20Nano-EEB23A)

</div>

Orbit mencatat peminjaman alat tanpa petugas. Mahasiswa membuka sesi dengan menempelkan **KTM** di rak; setiap alat membawa tag UHF RFID yang dipantau terus oleh reader. Alat yang diambil saat sesi tercatat sebagai pinjaman, alat yang keluar tanpa sesi memicu alarm, dan admin mengelola semuanya dari layar rak, PC, atau HP.

| Layar rak (menunggu KTM) | Sesi peminjaman |
|---|---|
| ![Layar rak menunggu KTM](docs/images/kiosk-idle.jpg) | ![Sesi peminjaman](docs/images/kiosk-session.jpg) |

| Admin di PC | Admin di HP |
|---|---|
| ![Monitor Alat di PC](docs/images/admin-monitor.jpg) | <img src="docs/images/admin-phone.jpg" alt="Ringkasan admin di HP" width="260"> |

<sub>Screenshot memakai data contoh dari demo statis, bukan data mahasiswa asli.</sub>

## Fitur

- **Sesi KTM.** Tempelkan KTM, ambil atau kembalikan alat, tekan Selesai. Sesi 60 detik, bertambah setiap ada alat bergerak.
- **Pemantauan rak terus-menerus.** Satu atau dua reader UHF; batas waktu tiap tag dipelajari dari pola bacaannya, sehingga alarm cepat tanpa alarm palsu dari tag yang sesekali tak terbaca.
- **Alarm.** Buzzer, overlay di layar, foto dan klip kamera (20 detik sebelum, 10 detik sesudah). KTM yang ditempel dalam 30 detik mengubah alarm jadi pinjaman.
- **Pengingat email.** Batas pinjam 1 hari; email dikirim saat batas tiba dan sehari setelahnya.
- **Admin di mana saja.** Layar rak, browser PC/HP (PWA), aplikasi Windows/Ubuntu, dan aplikasi Android yang bisa membaca KTM lewat NFC HP.
- **Login admin.** PIN, atau wajah di layar rak (dengan cek keaslian wajah).
- **Jalan tanpa perangkat keras.** Reader, NFC, dan kamera punya versi tiruan, jadi seluruh aplikasi bisa dicoba di laptop.

## Cara kerja

```mermaid
flowchart LR
    A[Tempelkan KTM] --> B{KTM terdaftar?}
    B -- belum --> R[Admin mendaftarkan<br/>NIM + KTM]
    B -- ya --> S[Sesi 60 detik]
    S --> T[Ambil alat] --> P[Dipinjam<br/>batas 1 hari]
    S --> K[Letakkan alat] --> Q[Dikembalikan]
    P --> E[Email saat batas tiba<br/>dan sehari setelahnya]
    X[Alat keluar tanpa sesi] --> Y[Alarm: buzzer,<br/>layar, foto + klip]
    Y -- KTM dalam 30 dtk --> P
    Z[Alat kembali tanpa sesi] --> V[Dikembalikan,<br/>belum diverifikasi admin]
```

| Halaman | Isi |
|---|---|
| `/kiosk` | Layar rak: papan alat di rak, siapa yang meminjam, mana yang terlambat atau hilang |
| `/admin` | Ringkasan, Monitor Alat (alarm, verifikasi, kelola unit), Mahasiswa, Riwayat + ekspor CSV/Excel/email, Keamanan (foto alarm, kamera tertutup, wajah admin, log login), Perekaman UHF |
| `/admin/register` | Daftar mahasiswa: NIM harus ada di Daftar NIM, lalu KTM dibaca lewat reader rak atau NFC HP (atau "Tidak punya KTM") |

## Perangkat

| Bagian | Model | Catatan |
|---|---|---|
| Komputer | NVIDIA Jetson Nano 4GB | JetPack 4.6.1, Ubuntu 18.04, Python 3.8 |
| Reader alat | HW-VX6336 UHF RFID (USB) | Satu atau dua reader, `/dev/rfid-reader*` dari udev rule |
| Reader KTM | RC522 NFC (SPI1, RST pin 22) | `NFC_READER_MODEL=pn532` untuk PN532 lama (I²C 0x24) |
| Kamera | Webcam USB | Foto alat, foto dan klip alarm, login wajah admin |
| Layar | Monitor sentuh | Chromium mode kiosk |

Aplikasi berjalan di `127.0.0.1:5000` pada Jetson. Akses dari luar hanya lewat Cloudflare Tunnel di balik Cloudflare Access (OTP email): `https://admin.labfabrikasi-itb.my.id`.

## Memulai

Butuh Python 3.8 atau lebih baru.

```bash
./setup.sh                                     # .venv, dependensi, .env dari .env.example
.venv/bin/python seed_database.py              # data contoh: mahasiswa + jenis alat
.venv/bin/python app.py                        # http://localhost:5000/kiosk
```

Opsional: `.venv/bin/pip install -r requirements-cv.txt` dan `.venv/bin/python scripts/fetch_face_models.py` untuk kamera dan login wajah.

> [!TIP]
> Tanpa reader dan kamera (bawaan `.env.example`), jalankan dengan `FLASK_ENV=development`, lalu `scripts/kiosk_demo.sh` memutar semua keadaan layar rak: tag di rak, sesi, pinjam, selesai, alarm. PIN admin bawaan `133133`.

**Demo statis** tanpa backend: `.venv/bin/python scripts/build_demo.py` menulis `demo/dist/`. Push ke `main` yang menyentuh UI membangun dan men-deploy demo ini ke Vercel.

**Tes:** `scripts/check.sh` (ruff + pytest). Kode harus tetap jalan di Python 3.8; `PY38=<python3.8> scripts/check.sh` juga menjalankan tes di 3.8.

## Deploy ke Jetson

Setiap deploy lewat tag Git supaya tercatat:

```bash
git tag -a v2026.12.17.5 -m v2026.12.17.5      # format vYYYY.MM.DD[.N]
git push origin main v2026.12.17.5
scripts/deploy_jetson.sh v2026.12.17.5
```

`deploy_jetson.sh` masuk ke Jetson lewat SSH (host `tpt-jetson` melalui Cloudflare, tanpa kabel) dan menjalankan `deploy/jetson/update.sh` milik tag itu: pytest di salinan staging, backup kode dan database ke `~/tpt-deploys/`, checkout, reload gunicorn, cek kesehatan, rollback otomatis kalau gagal.

> [!IMPORTANT]
> Jangan menyalin kode ke Jetson dengan rsync; selalu lewat tag. Lewat kabel LAN: `JETSON_HOST=tpt@10.42.0.14 scripts/deploy_jetson.sh <tag>`.

Pemasangan pertama dan akses SSH/Cloudflare: [deploy/jetson/README.md](deploy/jetson/README.md) (`install.sh`, coba dulu dengan `DRY_RUN=1`).

## Aplikasi admin

Halaman admin yang sama tersedia di tiga tempat. Semuanya membuka `https://admin.labfabrikasi-itb.my.id/admin`, jadi update web langsung terlihat tanpa build ulang.

| Aplikasi | Isi | Build |
|---|---|---|
| PWA | Pasang dari browser PC/HP ("Install" / "Add to Home Screen") | Ikut deploy web |
| Windows, Ubuntu | Electron, [`desktop/`](desktop/README.md) | GitHub Actions dari tag `desktop-vX.Y.Z` |
| Android | WebView + jembatan NFC untuk membaca KTM, [`android/`](android/README.md) | `cd android && ANDROID_HOME=~/android-sdk JAVA_HOME=~/jdk17 ./gradlew assembleDebug` |

Installer dan APK ada di [Releases](https://github.com/Naktekfis/tpt-rfid/releases). APK ditandatangani dengan kunci yang sama di setiap versi supaya bisa dipasang menimpa; naikkan `versionCode` di setiap rilis.

## Konfigurasi

Semua di `.env`; daftar lengkap di [`.env.example`](.env.example). Yang paling sering disentuh:

| Variabel | Bawaan | Keterangan |
|---|---|---|
| `FLASK_ENV` / `SECRET_KEY` | `development` / – | `production` dan kunci acak di Jetson |
| `ADMIN_PIN_HASH` | – | Diisi `scripts/set_admin_pin.py`; tanpa ini PIN `133133` berlaku |
| `RFID_READER_ENABLED`, `NFC_READER_ENABLED`, `CAMERA_ENABLED` | `false` | `true` di Jetson; `false` memakai tiruan |
| `RFID_READER_PORTS` | – | Dua reader di satu rak, mis. `/dev/rfid-reader-1,/dev/rfid-reader-2` |
| `RFID_ALARM_MAX_SECONDS` | `15` | Batas atas jeda sebelum alat dianggap keluar rak |
| `RFID_PRESENCE_ENGINE` | `v2` | Mesin pemantauan rak yang membunyikan alarm (`legacy`, `shadow`, `v2`) |
| `KIOSK_SESSION_SECONDS` | `60` | Lama sesi KTM |
| `ALARM_GRACE_SECONDS` | `30` | Batas waktu KTM mengubah alarm jadi pinjaman |
| `MAIL_USERNAME` / `MAIL_PASSWORD` | – | Gmail lab + App Password |
| `LOAN_REMINDERS_ENABLED` | `false` | Email pengingat otomatis |
| `FACE_LOGIN_ENABLED` | `false` | Login wajah admin di layar rak |

## Arsitektur

Flask 3 + SQLite (Flask-SQLAlchemy), template Jinja, CSS dan JavaScript tanpa framework, semua aset lokal sehingga layar rak jalan tanpa internet. Gunicorn di belakang systemd; tabel baru ditambahkan lewat `create_all`.

| Path | Isi |
|---|---|
| `app.py` | Membangun app (config, reader, kamera, layanan) + route halaman dan API lama |
| `routes/` | Blueprint: kiosk, admin, NFC, foto, login wajah, keamanan, PWA |
| `utils/models.py`, `utils/database_handler.py` | Tabel dan semua query |
| `utils/vx6336.py`, `utils/rfid_reader.py` | Protokol dan reader UHF (tiruan/asli), buzzer |
| `utils/presence_v2.py`, `utils/tool_presence.py` | Alat di rak atau keluar, alarm |
| `utils/kiosk.py` | State machine sesi kiosk |
| `utils/nfc_reader.py`, `utils/nfc_service.py` | Reader KTM (RC522 / PN532) |
| `utils/camera.py`, `utils/security.py` | Kamera, foto dan klip alarm, deteksi kamera tertutup |
| `utils/admin_face.py`, `utils/liveness.py` | Login wajah admin |
| `utils/loan_reminders.py`, `utils/roster.py` | Email pengingat, Daftar NIM |
| `templates/`, `static/` | Halaman; `templates/<halaman>.html` berpasangan dengan `static/js/<halaman>.js`; warna dan font di `static/css/tokens.css` |
| `android/`, `desktop/` | Aplikasi admin Android dan Windows/Ubuntu |
| `deploy/jetson/`, `scripts/` | Instalasi, update, dan alat bantu |

Mahasiswa dan alat yang dihapus hanya disembunyikan; riwayat peminjaman tetap utuh.

> [!NOTE]
> Model wajah memakai lisensinya masing-masing: YuNet/SFace (Apache-2.0), anti-spoof-mn3 (MIT), MiniFASNet (Apache-2.0), dan ArcFace `w600k_mbf` dari InsightFace yang **hanya untuk riset non-komersial**. Untuk pemakaian komersial, set `FACE_RECOGNIZER=sface`.

## Runbook

**Ganti PIN admin.** Di terminal Jetson (ketik sendiri, jangan dibagikan):
```bash
cd ~/tpt-rfid && .venv/bin/python scripts/set_admin_pin.py
kill -HUP $(systemctl show -p MainPID --value tpt-rfid)
```

**Daftarkan wajah admin.** Di layar rak: Admin → login PIN → Keamanan → Wajah admin → isi nama → Daftarkan wajah → lihat kamera saat hitungan 3-2-1.

**Alarm berbunyi.** Kembalikan alat ke rak, atau peminjam menempelkan KTM dalam 30 detik. Untuk alarm palsu, admin menekan **Matikan alarm** di Monitor Alat; foto dan klipnya ada di Keamanan.

**Hapus mahasiswa atau alat.** Mahasiswa/Alat → Kelola ▾ → Hapus. Ditolak kalau masih ada pinjaman aktif.

**Kirim email uji.** Di Jetson: `MAIL_LIVE_TO=alamat@contoh.com .venv/bin/python -m pytest -q tests/test_mail_live.py`.

**Layar rak tertutup.** Klik dua kali ikon **Lab Fabrikasi** di desktop Jetson.

## Troubleshooting

> [!TIP]
> Tampilan layar rak tidak berubah setelah deploy? Tekan **Ctrl+Shift+R** di layar rak.

**"Pembaca KTM tidak terhubung" atau alat tidak terbaca.** Di Jetson: `curl -s 127.0.0.1:5000/api/devices/status`, lalu cabut-pasang USB reader. Log: `journalctl -u tpt-rfid -n 100`.

**Login wajah sering ditolak.** Log login di Keamanan mencatat alasannya. Daftarkan ulang wajah dengan cahaya yang sama, atau atur `FACE_MATCH_THRESHOLD`. PIN selalu bisa dipakai.

**Email pengingat masuk Spam.** Tandai "Bukan spam" sekali di kotak masuk penerima. Riwayat kirim ada di Riwayat → Email pengingat.

**`ssh tpt-jetson` minta login di browser.** Sesi Cloudflare Access kedaluwarsa; jalankan `cloudflared access login https://ssh.labfabrikasi-itb.my.id`.

## Dokumen terkait

- [deploy/jetson/README.md](deploy/jetson/README.md): pemasangan perangkat, Cloudflare Tunnel dan SSH; [NFC_ROLLOUT.md](deploy/jetson/NFC_ROLLOUT.md): peralihan ke KTM
- [android/README.md](android/README.md), [android/BRIDGE.md](android/BRIDGE.md), [desktop/README.md](desktop/README.md): aplikasi admin
- [AGENTS.md](AGENTS.md): aturan kerja kode dan agen; `.claude/knowledge/`: platform target, reader VX6336, model wajah
- [docs/hardware](docs/hardware): manual reader

<div align="center"><sub>Dikembangkan bersama Lab Fabrikasi Teknik Fisika ITB.</sub></div>
