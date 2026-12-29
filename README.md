<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="static/assets/orbit-light.svg">
  <img src="static/assets/orbit.svg" alt="Orbit" width="280">
</picture>

**Open-rack RFID-based Borrowing and Inventory Tracking**

[Cara kerja](#cara-kerja) · [Memulai](#memulai) · [Deploy](#deploy-ke-jetson) · [Aplikasi admin](#aplikasi-admin) · [Konfigurasi](#konfigurasi) · [Runbook](#runbook)

![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-0A464E)
![Flask 3](https://img.shields.io/badge/flask-3-0A464E)
![Jetson Nano](https://img.shields.io/badge/target-Jetson%20Nano-EEB23A)

</div>

Orbit mencatat peminjaman alat Lab Fabrikasi Teknik Fisika ITB tanpa petugas. Peminjam membuka sesi di station dengan menempelkan **KTM** atau memindai QR dengan passkey HP; setiap alat membawa tag UHF RFID yang dipantau terus oleh reader. Alat yang diambil saat sesi tercatat sebagai pinjaman, alat yang dikembalikan ke rak langsung tercatat kembali tanpa login, dan alat yang keluar tanpa sesi memicu alarm. Admin mengelola semuanya dari layar station, PC, atau HP.

| Layar station (menunggu KTM) | Sesi peminjaman |
|---|---|
| ![Layar station menunggu KTM](docs/images/station-idle.jpg) | ![Sesi peminjaman](docs/images/station-session.jpg) |

| Admin di PC | Admin di HP |
|---|---|
| ![Monitor Alat di PC](docs/images/admin-monitor.jpg) | <img src="docs/images/admin-phone.jpg" alt="Ringkasan admin di HP" width="260"> |

<sub>Screenshot memakai data contoh dari demo statis, bukan data mahasiswa asli.</sub>

## Fitur

- **Sesi pinjam.** Tempelkan KTM atau pindai QR station dengan HP (passkey), ambil alat, tekan Selesai. Sesi 60 detik, bertambah setiap ada alat bergerak.
- **Kembali tanpa login.** Alat yang terbaca lagi di rak langsung tercatat kembali, juga di tengah sesi orang lain.
- **Pemantauan rak terus-menerus.** Dua reader UHF (Electron EL-UHF-RMT01 dan HW-VX6336) membaca bersamaan; batas waktu tiap tag dipelajari dari pola bacaannya, sehingga alarm cepat tanpa alarm palsu dari tag yang sesekali tak terbaca.
- **Diambil tanpa izin.** Buzzer, overlay di layar, foto dan klip kamera (20 detik sebelum, 10 detik sesudah). Sesi yang dibuka dalam 60 detik mengubahnya jadi pinjaman; kalau tidak, alat ditandai sampai terbaca lagi di rak.
- **Peminjam.** Mahasiswa (NIM harus ada di Daftar NIM) dan non-mahasiswa (dosen, tendik, lain-lain), didaftarkan admin dalam empat langkah: data diri, foto wajah, KTM, hubungkan HP.
- **Pengingat email.** Batas pinjam 1 hari; email dikirim saat batas tiba dan sehari setelahnya.
- **Analitik.** Pemakaian per jam buka, alat yang habis di rak, statistik peminjam, ekspor PDF A4.
- **Admin di mana saja.** Layar station, browser PC/HP (PWA), aplikasi Windows/Ubuntu, dan aplikasi Android yang bisa membaca KTM lewat NFC HP.
- **Login admin.** PIN, atau wajah di layar station (dengan cek keaslian wajah).
- **Photobooth.** Untuk pengunjung acara: kamera station, beberapa jepretan jadi satu strip, diunduh lewat QR. Detail di [docs/PHOTOBOOTH.md](docs/PHOTOBOOTH.md).
- **Jalan tanpa perangkat keras.** Reader, NFC, dan kamera punya versi tiruan, jadi seluruh aplikasi bisa dicoba di laptop.

## Cara kerja

```mermaid
flowchart LR
    A[KTM atau QR + passkey] --> B{Terdaftar?}
    B -- belum --> R[Admin mendaftarkan<br/>peminjam]
    B -- ya --> S[Sesi 60 detik]
    S --> T[Ambil alat] --> P[Dipinjam<br/>batas 1 hari]
    P --> E[Email saat batas tiba<br/>dan sehari setelahnya]
    K[Alat terbaca lagi di rak] --> Q[Dikembalikan,<br/>tanpa login]
    X[Alat keluar tanpa sesi] --> Y[Diambil tanpa izin:<br/>buzzer, layar, foto + klip]
    Y -- sesi dalam 60 dtk --> P
    Y -- kembali ke rak --> Q
```

| Halaman | Isi |
|---|---|
| `/` | Layar station: menunggu KTM/QR, sesi pinjam, alarm |
| `/station` | Papan rak: alat di rak, siapa yang meminjam, mana yang terlambat atau hilang |
| `/admin` | Ringkasan, Monitor Alat, Peminjam, Riwayat + ekspor CSV/Excel/email, Keamanan (foto dan klip alarm, kamera tertutup, wajah admin, log login), Analitik, Perekaman UHF, Photobooth |
| `/admin/register` | Daftar mahasiswa (`/admin/register/non` untuk non-mahasiswa): data diri, foto wajah, KTM lewat reader station atau NFC HP, hubungkan HP |
| `/p/<token>`, `/t/<token>` | Login dan pendaftaran passkey HP dari QR station |
| `/photobooth`, `/pb/<token>` | Photobooth dan halaman unduh strip |

## Perangkat

| Bagian | Model | Catatan |
|---|---|---|
| Komputer | NVIDIA Jetson Nano 4GB | JetPack 4.6.1, Ubuntu 18.04, Python 3.8 |
| Reader alat | Electron EL-UHF-RMT01 (M100, USB-TTL CP2102) + HW-VX6336 | Membaca bersamaan; RMT01 di 15 dBm, VX6336 sekaligus buzzer. Nama port tetap dari `deploy/jetson/99-tpt-rfid-reader.rules` |
| Reader KTM | PN532 NFC (I²C 0x24) | `NFC_READER_MODEL=rc522` untuk RC522 (SPI1, RST pin 22) |
| Kamera | Webcam USB | Foto alat, foto dan klip alarm, login wajah admin, photobooth |
| Layar | Monitor sentuh | Chromium mode kiosk |

Aplikasi berjalan di `127.0.0.1:5000` pada Jetson. Akses dari luar hanya lewat Cloudflare Tunnel di balik Cloudflare Access (OTP email): `https://admin.labfabrikasi-itb.my.id`.

## Memulai

Butuh Python 3.8 atau lebih baru.

```bash
./setup.sh                                     # .venv, dependensi, .env dari .env.example
.venv/bin/python seed_database.py              # data contoh: mahasiswa + jenis alat
.venv/bin/python app.py                        # http://localhost:5000/station
```

Opsional: `.venv/bin/pip install -r requirements-cv.txt` dan `.venv/bin/python scripts/fetch_face_models.py` untuk kamera dan login wajah.

> [!TIP]
> Tanpa reader dan kamera (bawaan `.env.example`), jalankan dengan `FLASK_ENV=development`, lalu `scripts/station_demo.sh` memutar semua keadaan layar station: tag di rak, sesi, pinjam, selesai, alarm. PIN admin bawaan `133133`.

**Demo statis** tanpa backend: `.venv/bin/python scripts/build_demo.py` menulis `demo/dist/`. Push ke `main` yang menyentuh UI membangun dan men-deploy demo ini ke Vercel.

**Tes:** `scripts/check.sh` (ruff + pytest). Kode harus tetap jalan di Python 3.8; `PY38=<python3.8> scripts/check.sh` juga menjalankan tes di 3.8.

**Panduan booth Orbit** tersedia di [katalog publik](https://panduan-orbit-booth.rusticroot32.chatgpt.site).
Ikon buku di bawah tombol **Review** menampilkan QR dan tautan langsung.
Setel `GUIDEBOOK_URL` jika katalog dipindah. Katalog ini di-host di Sites dari
[repo Orbit](https://github.com/masloveitb-blip/tpt-rfid-orbit).

## Deploy ke Jetson

Setiap deploy lewat tag Git supaya tercatat:

```bash
git tag -a v2026.12.17.5 -m v2026.12.17.5      # format vYYYY.MM.DD[.N]
git push origin main v2026.12.17.5
scripts/deploy_jetson.sh v2026.12.17.5
```

`deploy_jetson.sh` masuk ke Jetson lewat SSH (host `tpt-jetson` melalui Cloudflare, tanpa kabel) dan menjalankan `deploy/jetson/update.sh` milik tag itu: pasang dependensi kalau berubah, pytest di salinan staging, backup kode dan database ke `~/tpt-deploys/`, checkout, ganti worker gunicorn, cek kesehatan, rollback otomatis kalau gagal.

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
| `FLASK_ENV` / `SECRET_KEY` | – / – | Wajib: `development` atau `production`. Production butuh kunci acak |
| `ADMIN_PIN_HASH` | – | Diisi `scripts/set_admin_pin.py` (PIN tepat 6 angka); wajib di production. Di development, tanpa ini PIN `133133` berlaku |
| `RFID_READER_ENABLED`, `NFC_READER_ENABLED`, `CAMERA_ENABLED` | `false` | `true` di Jetson; `false` memakai tiruan |
| `RFID_READER_MODEL` | `vx6336` | `rmt01` di Jetson |
| `RFID_READER_PORT` / `RFID_VX6336_PORTS` | `/dev/ttyUSB0` / – | Port RMT01, dan VX6336 yang ikut membaca (mis. `/dev/rfid-reader-2`) |
| `RFID_RMT01_POWER` | – | Daya RMT01 dalam dBm (Jetson: `15`) |
| `NFC_READER_MODEL` | `pn532` | `rc522` untuk reader SPI |
| `RFID_ALARM_MAX_SECONDS` | `15` | Batas atas jeda sebelum alat dianggap keluar rak |
| `RFID_PRESENCE_ENGINE` | `v2` | Mesin pemantauan rak yang membunyikan alarm (`legacy`, `shadow`, `v2`) |
| `STATION_SESSION_SECONDS` | `60` | Lama sesi KTM |
| `ALARM_GRACE_SECONDS` | `60` | Batas waktu sesi mengubah alarm jadi pinjaman |
| `MAIL_USERNAME` / `MAIL_PASSWORD` | – | Gmail lab + App Password |
| `LOAN_REMINDERS_ENABLED` | `false` | Email pengingat otomatis |
| `FACE_LOGIN_ENABLED` | `false` | Login wajah admin di layar station |
| `WEBAUTHN_RP_ID` / `PHONE_BASE_URL` | domain admin | Passkey HP; harus sama dengan domain yang dibuka HP |
| `PHOTOBOOTH_BASE_URL` | = `PHONE_BASE_URL` | Host link unduh photobooth |

## Arsitektur

Flask 3 + SQLite (Flask-SQLAlchemy), template Jinja, CSS dan JavaScript tanpa framework, semua aset lokal sehingga station jalan tanpa internet. Gunicorn di belakang systemd; tabel baru ditambahkan lewat `create_all`.

| Path | Isi |
|---|---|
| `app.py` | Membangun app (config, reader, kamera, layanan) + route halaman dan API lama |
| `routes/` | Blueprint: station, admin, NFC, login HP, foto, login wajah, keamanan, analitik, photobooth, PWA |
| `utils/models.py`, `utils/database_handler.py` | Tabel dan semua query |
| `utils/rmt01.py`, `utils/rmt01_reader.py` | Protokol dan reader EL-UHF-RMT01 |
| `utils/vx6336.py`, `utils/rfid_reader.py` | Protokol VX6336, reader UHF (tiruan/asli), buzzer, pembagian waktu RF antar-reader |
| `utils/presence_v2.py`, `utils/tool_presence.py` | Alat di rak atau keluar, alarm, pengembalian |
| `utils/station.py` | State machine sesi station |
| `utils/phone_login.py` | Login passkey HP lewat QR |
| `utils/nfc_reader.py`, `utils/nfc_service.py` | Reader KTM (PN532 / RC522) |
| `utils/camera.py`, `utils/security.py` | Kamera, foto dan klip alarm, deteksi kamera tertutup |
| `utils/admin_face.py`, `utils/liveness.py` | Login wajah admin |
| `utils/loan_reminders.py`, `utils/roster.py`, `utils/borrowers.py` | Email pengingat, Daftar NIM, peminjam non-mahasiswa |
| `utils/analytics.py`, `utils/analytics_pdf.py` | Analitik dan PDF-nya |
| `utils/photobooth.py` | Photobooth |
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

**Daftarkan wajah admin.** Di layar station: Admin → login PIN → Keamanan → Wajah admin → isi nama → Daftarkan wajah → lihat kamera saat hitungan 3-2-1.

**Alarm berbunyi.** Kembalikan alat ke rak, atau peminjam membuka sesi dalam 60 detik. Alat yang tidak kembali tercatat "Diambil tanpa izin" sampai terbaca lagi di rak; foto dan klipnya ada di Keamanan.

**Hapus peminjam atau alat.** Peminjam/Alat → Kelola ▾ → Hapus. Ditolak kalau masih ada pinjaman aktif.

**Kirim email uji.** Di Jetson: `MAIL_LIVE_TO=alamat@contoh.com .venv/bin/python -m pytest -q tests/test_mail_live.py`.

**Keluar ke desktop.** Di layar station: Admin → Lainnya → Keluar ke desktop. Mode Admin ikut berakhir.

**Layar station tertutup.** Klik dua kali ikon **Lab Fabrikasi** di desktop Jetson.

## Troubleshooting

> [!TIP]
> Tampilan station tidak berubah setelah deploy? Tekan **Ctrl+Shift+R** di layar station.

**"Pembaca KTM tidak terhubung" atau alat tidak terbaca.** Di Jetson: `curl -s 127.0.0.1:5000/api/devices/status`, lalu cabut-pasang USB reader. Log: `journalctl -u tpt-rfid -n 100`.

**Login wajah sering ditolak.** Log login di Keamanan mencatat alasannya. Daftarkan ulang wajah dengan cahaya yang sama, atau atur `FACE_MATCH_THRESHOLD`. PIN selalu bisa dipakai.

**Email pengingat masuk Spam.** Tandai "Bukan spam" sekali di kotak masuk penerima. Riwayat kirim ada di Riwayat → Email pengingat.

**`ssh tpt-jetson` minta login di browser.** Sesi Cloudflare Access kedaluwarsa; jalankan `cloudflared access login https://ssh.labfabrikasi-itb.my.id`.

## Dokumen terkait

- [deploy/jetson/README.md](deploy/jetson/README.md): pemasangan perangkat, Cloudflare Tunnel dan SSH
- [android/README.md](android/README.md), [android/BRIDGE.md](android/BRIDGE.md), [desktop/README.md](desktop/README.md): aplikasi admin
- [docs/PHOTOBOOTH.md](docs/PHOTOBOOTH.md): photobooth
- [docs/hardware/vx6336](docs/hardware/vx6336): manual reader VX6336

<div align="center"><sub>Dikembangkan bersama Lab Fabrikasi Teknik Fisika ITB.</sub></div>
