# Photobooth — Dokumentasi Teknis

Fitur photobooth untuk pengunjung acara (mis. Capstone Design). Admin membuka mode photobooth di layar station. Pengunjung berfoto tanpa login, lalu mengunduh hasilnya di HP lewat QR. Tidak ada nama, email, atau data pribadi lain yang disimpan.

Menu: **Lainnya ▸ Photobooth** (`/admin/photobooth`).

## Alur

1. **Admin** (sudah login, di layar station) memilih tema, jumlah foto (2/3/4), dan posisi logo (atas/tengah/bawah). Pilihan diingat di `localStorage` (`photobooth-layout`). Tombol **Mulai mode photobooth** membuka `/admin/photobooth/booth?layout=<id>`. Tombol ini hanya tampil di layar station, karena yang dipakai adalah kamera station.
2. **Layar booth** tampil penuh tanpa menu admin. Live preview digambar di tiap slot overlay.
3. **Setiap foto diawali tekan tombol**: **Mulai foto** untuk foto pertama, lalu **Ambil foto N**. Hitung mundur 3-2-1 baru berjalan setelah tombol ditekan, disertai beep dari buzzer reader. Setelah itu ada kilatan layar dan server mengambil frame.
4. Setelah N foto, server menyusun **strip 1080×1920** (JPEG) dan menyimpan **foto polos** tiap shot.
5. Layar menampilkan hasil dan **QR** ke `https://foto.labfabrikasi-itb.my.id/pb/<token>`. Ada tombol **Ulangi** (hapus hasil, foto lagi) dan **Selesai**. Layar kembali ke awal setelah 60 detik tanpa aktivitas.
6. **HP pengunjung** membuka `/pb/<token>`: strip dengan tombol **Unduh foto**, plus bagian **Foto polos** berisi setiap shot dengan tombol unduhnya masing-masing.
   **Akses cepat dari station** (tanpa login admin): ketuk tab "Pembaca kartu" di kanan tengah layar idle 5× dalam 2,5 detik. Station membuka `/photobooth`: halaman pilih tata letak (form yang sama dengan halaman admin, pilihan terakhir diingat), lalu **Mulai mode photobooth** membuka booth di `/photobooth?layout=<id>`. Route ini hanya untuk browser station sendiri (`is_station_request`); dari jaringan lain 404. Tombol Keluar di mode ini kembali ke `/`.
7. **Keluar dari mode booth**: ketuk tombol **Keluar** (pojok kanan atas), lalu ketuk lagi dalam 3 detik ("Ketuk lagi untuk keluar"). Tahan 3 detik dulu dipakai, tapi di layar sentuh tekan lama dibatalkan browser.

## Berkas

| Berkas | Isi |
|---|---|
| `utils/photobooth.py` | Logika tanpa Flask: daftar layout, deteksi slot, komposisi, penyimpanan, state machine pengambilan foto, `build_photobooth(app, camera, beep)` |
| `routes/photobooth_routes.py` | Blueprint `create_photobooth_blueprint(...)`: halaman admin, API booth, halaman publik `/pb`, kunci host `foto` |
| `utils/camera.py` | `OpenCVCamera.request_size()` / `size_pending()` / `frame_size()`: ganti ukuran tangkapan untuk foto booth |
| `templates/admin_photobooth.html` + `static/js/admin_photobooth.js` | Halaman pengaturan admin |
| `templates/photobooth_booth.html` + `static/js/photobooth_booth.js` | Layar booth (station) |
| `templates/photobooth_download.html` | Halaman unduh publik (CSS inline, tidak memuat apa pun di luar `/pb/`) |
| `static/css/photobooth.css` | Gaya halaman admin dan booth |
| `static/photobooth/overlays/<tema>/<tema>_<n>-photos_band-<band>.png` | 36 overlay (4 tema × 3 jumlah × 3 posisi) |
| `tests/test_photobooth.py` | Tes lengkap (layout, slot, komposisi, store, alur tekan-tombol, ukuran kamera, rute, kunci host) |

Diregistrasi di `app.py` setelah blueprint analytics: `photobooth = build_photobooth(app, camera, beep=rfid_reader.beep)`.

## Overlay dan slot

- **Nama file adalah layout-nya**: `<tema>_<n>-photos_band-<top|middle|bottom>.png`, dicocokkan dengan `LAYOUT_RE`. Id layout = nama file tanpa `.png`. Klien hanya boleh mengirim id yang ada di daftar, jadi parameter dari klien tidak pernah menjadi path file.
- Semua overlay berukuran **1080×1920 RGBA**. Slot foto adalah area dengan **alpha = 0**.
- `slot_boxes(alpha)` mencari slot otomatis. Baris yang berisi piksel transparan membentuk pita; di dalam setiap pita, rentang kolom transparan menjadi slot. Urutannya urutan baca (atas → bawah, kiri → kanan), sehingga susunan bertumpuk maupun grid 2×2 sama-sama didukung. Rentang di bawah 40 px diabaikan karena itu sisa anti-aliasing.
- **Menambah overlay baru tidak perlu mengubah kode**: cukup simpan PNG dengan pola nama di atas, lalu restart app. Daftar layout dibaca sekali saat app mulai.
- `OverlayCache` men-decode setiap PNG sekali dan menyimpan slot-nya.

## Komposisi

- `compose(frames, overlay_rgba, boxes)`: setiap frame di-*cover-crop* (potong tengah) ke rasio slot, **di-mirror** (seperti cermin, sama dengan preview), di-resize ke ukuran slot, lalu overlay di-alpha-blend di atasnya. Hasilnya JPEG kualitas 90.
- `plain_jpeg(frame)`: foto polos berupa **frame kamera utuh tanpa crop dan tanpa mirror**, sehingga tulisan di latar terbaca normal. Sisi terpanjang dibatasi 2560 px (tidak pernah di-upscale), JPEG kualitas 85. Untuk halaman unduh, `thumb_jpeg` membuat thumbnail sisi terpanjang 480 px (kualitas 80).

## Resolusi kamera

Kamera station dipakai bersama modul lain (buffer klip keamanan 5 fps, deteksi kamera tertutup, foto alat, login wajah) dan biasanya berjalan di **640×480**. Supaya foto booth tetap setajam mungkin tanpa membebani Jetson terus-menerus:

- Saat tombol ditekan, photobooth memanggil `camera.request_size(still_size)`. Thread kamera menerapkannya sebelum `read()` berikutnya: set FOURCC **MJPG** (ukuran besar butuh MJPG lewat USB 2), lalu width dan height. Driver V4L2 memilih ukuran terdekat yang didukung, yang untuk permintaan besar biasanya **ukuran maksimum kamera**. Ukuran sebenarnya bisa dibaca di `camera.status()["frame_size"]` dan di log `Camera 0 size WxH (asked ...)`.
- Peralihan berjalan **selama hitung mundur**. Saat pengambilan, `_grab()` menunggu `size_pending()` selesai (maks. `size_wait` = 4 detik), lalu mengambil frame dengan stempel waktu **setelah** peralihan, agar tidak terambil frame lama yang kecil.
- Setelah setiap shot (dan saat sesi berakhir atau gagal, lewat `finally`), ukuran dikembalikan dengan `request_size(None)`. FOURCC tetap MJPG; itu tidak masalah di 640×480.
- `OpenCVCamera.jpeg()` (dipakai `/camera/stream`) memperkecil frame yang lebih lebar dari 1280 px, supaya stream tetap ringan selama mode resolusi tinggi.
- Selama peralihan (sekitar 0,5–1,5 detik, tergantung kamera), `camera.read()` milik modul lain bisa sebentar mengembalikan frame lama atau `None`. Buffer klip keamanan menyimpan JPEG per frame, jadi frame besar yang terselip di dalam klip tidak merusaknya.
- Atur lewat `PHOTOBOOTH_STILL_WIDTH` / `PHOTOBOOTH_STILL_HEIGHT` (default 3840×2160 = "seberapa besar pun yang ada"). Isi `0` untuk mematikan peralihan, sehingga foto diambil di 640×480.

## State machine pengambilan foto (`Photobooth`)

Satu sesi aktif sekaligus. `start()` yang baru membatalkan sesi yang sedang berjalan. Loop berjalan di thread daemon dan browser hanya polling, jadi gambar tidak pernah datang dari klien.

```
start(layout, shoot) ─▶ [waiting] ─shoot()─▶ [countdown 3-2-1] ─▶ grab ─▶ (shot < N) ─▶ [waiting] …
                           │ 120 s tanpa tekan                         └▶ (shot = N) ─▶ [composing] ─▶ ready
                           └──────────▶ failed "Waktu habis"
```

- `BoothCapture.phase`: `waiting` | `countdown` | `composing`. `state`: `running` | `ready` | `failed`.
- `flash` (`flash_seq`) bertambah di setiap shot; halaman memakainya untuk memicu kilatan dan membekukan slot.
- `shoot(token)` hanya diterima di fase `waiting`; di luar itu muncul `PhotoboothError` (HTTP 409).
- `BoothSettings`: `countdown` (3), `still_size`, `size_wait` (4 s), `shot_timeout` (120 s), `frame_wait` (3 s, kamera tidak mengirim frame → gagal), `expires` (600 s, sesi selesai dilupakan dari memori).
- Beep: `active=2` per hitungan dan `active=6` untuk shutter, lewat `rfid_reader.beep` (kesalahan buzzer tidak menghentikan sesi).

## Penyimpanan (`PhotoboothStore`)

- Folder `PHOTOBOOTH_DIR` (default `instance/photobooth/`, tidak ikut git dan tidak dilayani `/static`).
- Satu **set** per token: `<token>.jpg` (strip) dan `<token>.1.jpg` … `<token>.N.jpg` (polos) dan thumbnail `<token>.51.jpg` … (indeks 50 + n). Token berasal dari `secrets.token_urlsafe(16)` (128 bit, karakter `[A-Za-z0-9_-]`, tanpa titik). Strip ditulis terakhir sebagai penanda set lengkap. Setiap file ditulis lewat `.tmp` lalu `os.replace`.
- `get(token, index)` memvalidasi token dengan `TOKEN_RE` dan index 0–99, lalu memeriksa umur strip ≤ `PHOTOBOOTH_TTL_DAYS` (dilewati kalau 0).
- `purge()` dipanggil setiap kali menyimpan: set yang lebih tua dari TTL dihapus, lalu set terlama dibuang sampai total ≤ `PHOTOBOOTH_MAX_STORAGE_BYTES` (dicatat sebagai warning di log). Rute `/pb/*` dibatasi 300 per menit per IP. Penghapusan selalu per set, tidak per file.
- **Ulangi** memanggil `delete(token)`, yang menghapus seluruh set.

## Rute

| Rute | Akses | Keterangan |
|---|---|---|
| `GET /admin/photobooth` | admin | Halaman pengaturan |
| `GET /admin/photobooth/booth?layout=` | admin | Layar booth; memberi **booth pass** |
| `GET /api/admin/photobooth/layouts` | admin | Daftar layout + status kamera |
| `GET /api/photobooth/slots/<layout>` | admin / pass | Kotak slot (untuk preview) |
| `POST /api/photobooth/start` `{layout, shoot}` | admin / pass | Mulai sesi; `shoot: true` = langsung tekan foto 1 |
| `POST /api/photobooth/shoot/<capture>` | admin / pass | Tekan untuk shot berikutnya |
| `GET /api/photobooth/status/<capture>` | admin / pass | Fase, hitungan, `photo_token`, `download_url`, `preview_url` |
| `POST /api/photobooth/cancel/<capture>` | admin / pass | Batalkan sesi |
| `GET /api/photobooth/photo/<token>/qr` | admin / pass | PNG QR (data URL) memakai `utils.phone_login.qr_png` |
| `GET /api/photobooth/photo/<token>/preview` | admin / pass | Strip untuk layar hasil |
| `POST /api/photobooth/photo/<token>/delete` | admin / pass | Ulangi |
| `POST /api/photobooth/exit` | – | Cabut booth pass |
| `GET /pb/<token>` | **publik** | Halaman unduh |
| `GET /pb/<token>/foto.jpg[?dl=1]` | **publik** | Strip (`dl=1` → attachment) |
| `GET /pb/<token>/foto-<n>.jpg[?dl=1]` | **publik** | Foto polos ke-n |
| `GET /pb/<token>/thumb-<n>.jpg` | **publik** | Thumbnail foto polos ke-n (set lama: file penuh) |

- Semua POST memakai CSRF (`X-CSRFToken`, lewat `UI.postJSON`).
- Rate limit: start 20/menit, shoot 60/menit, rute publik 30/menit per IP (`client_ip`, yang membaca `CF-Connecting-IP` dari cloudflared).
- Foto yang tidak ada mengembalikan **404 teks biasa**, bukan handler 404 global app yang me-redirect ke station.

### Booth pass

Membuka layar booth menyimpan `session["photobooth_until"] = now + PHOTOBOOTH_SESSION_HOURS` (default 12 jam). API booth menerima admin **atau** pass ini, sehingga acara tetap berjalan walaupun sesi login wajah (15 menit) sudah habis. Pass tidak membuka halaman admin lain. Pass dicabut lewat `/api/photobooth/exit` (tombol Keluar).

## Akses publik: link di host admin

`admin.labfabrikasi-itb.my.id` ada di balik **Cloudflare Access** (OTP email), sehingga HP pengunjung tidak bisa membuka link tanpa pengecualian. Link QR memakai host admin dengan **Access Bypass** untuk path `/pb` (seperti bypass `/p`):

- `PHOTOBOOTH_BASE_URL` (default kosong) menjadi basis link QR. Kalau kosong, dipakai `PHONE_BASE_URL`.
- **Cloudflare**: di Access, tambahkan aplikasi Bypass untuk `admin.labfabrikasi-itb.my.id/pb`. Host terpisah (mis. `foto.*`) opsional dan bukan default.
- **Kunci host** (`lock_public_host`, `before_app_request`): kalau `request.host` sama dengan host `foto`, semua path di luar `/pb/` mendapat 404, termasuk untuk browser yang punya cookie admin. Kunci ini hanya aktif kalau host `PHOTOBOOTH_BASE_URL` berbeda dengan host `PHONE_BASE_URL`.
- Host diambil dari header `Host` yang diteruskan cloudflared. App tidak memakai ProxyFix.
- Halaman `/pb/<token>` sengaja mandiri (CSS inline, favicon `data:`), sehingga tidak butuh `/static`.

## Konfigurasi (`config.py`)

| Variabel | Default | Arti |
|---|---|---|
| `PHOTOBOOTH_BASE_URL` | kosong (`PHONE_BASE_URL`) | Basis link QR; kalau host-nya berbeda, dikunci ke `/pb/*` |
| `PHOTOBOOTH_DIR` | `instance/photobooth` | Folder penyimpanan |
| `PHOTOBOOTH_TTL_DAYS` | `0` | Umur link dan file; 0 = tanpa kedaluwarsa (hanya batas ukuran yang menghapus) |
| `PHOTOBOOTH_MAX_STORAGE_BYTES` | 1 GiB | Batas folder; set terlama dihapus |
| `PHOTOBOOTH_COUNTDOWN` | `3` | Detik hitung mundur per shot |
| `PHOTOBOOTH_STILL_WIDTH` / `_HEIGHT` | `3840` / `2160` | Ukuran yang diminta ke kamera per shot; `0` = tanpa peralihan |
| `PHOTOBOOTH_SESSION_HOURS` | `12` | Lama booth pass |

Photobooth **tidak tersedia** (tombol dimatikan, `start` mengembalikan 503) kalau `CAMERA_ENABLED=false` atau OpenCV belum terpasang.

## Pengujian

```bash
.venv/bin/python -m pytest -q tests/test_photobooth.py   # 70 tes
scripts/check.sh                                          # ruff + seluruh tes
```

Tes memakai jam palsu (`FakeClock`), kamera palsu (`FrameCamera`, `SizingCamera`, `FakeCap`), dan pengunjung palsu yang otomatis menekan tombol saat fase `waiting` (`make_booth(press=True)`).

Uji manual di laptop:

```bash
CAMERA_ENABLED=true .venv/bin/python app.py
# buka http://localhost:5000/admin/photobooth (PIN dev 133133 jika ADMIN_PIN_HASH kosong)
```

Link di QR mengarah ke host `foto`. Saat uji lokal, buka `http://localhost:5000/pb/<token>` langsung.

## Batasan yang diketahui

- Peralihan resolusi **belum diuji di kamera station sungguhan**. Kalau driver menolak ukuran besar atau peralihannya lebih lama dari hitung mundur, `_grab` menunggu maksimal 4 detik lalu tetap mengambil frame terbaru. Cek log `Camera 0 size ...` dan dimensi foto polos.
- Strip ukurannya tetap 1080×1920. Resolusi tinggi hanya membuat slot lebih tajam, karena gambar diperkecil, bukan diperbesar.
- Pada susunan 4 foto, slotnya tegak, sehingga sisi kiri-kanan gambar kamera banyak terpotong.
- Sesi admin tetap aktif di browser station selama mode booth. Di kiosk tanpa address bar, pengunjung tidak bisa pindah ke halaman admin.
- Layar booth belum dicek secara visual di layar station (orientasi atau ukuran layar).
