"""PC/HP versions of Daftar mahasiswa and Login (content differs from the kiosk: no keypad, camera/NFC per device).
Usage: dmk.py daftar|login pc|hp"""

import re
import sys

sys.path.insert(
    0,
    "/tmp/claude-1000/-home-ahmad-tpt-rfid/848e7023-643a-4d13-81fe-3a7540331462/scratchpad",
)
import pmk  # noqa: E402

S, P = pmk.S, pmk.P


def daftar_body(device):
    s = open(f"{S}/shot/Main.html").read()
    body = s[s.index('<div class="page page--admin"') : s.rindex("</main>")]
    body = pmk.to_blobs(body)
    # NIM: the device keyboard, no on-screen pad.
    body = re.sub(
        r'<input class="input input--nim"[^>]*>',
        '<input class="input input--nim" id="nim" name="nim" type="text" inputmode="numeric" maxlength="8" value="13321045" aria-describedby="nim-hint nim-match">',
        body,
    )
    body = body.replace(
        "Ketuk kotak untuk mengetik. 8 digit, diawali 133.", "8 digit, diawali 133."
    )
    body = body.replace(
        "<p>Ketik NIM, foto wajah, lalu tempelkan kartu.</p>",
        "<p>Ketik NIM, foto wajah, lalu tempelkan kartu.</p>"
        if device == "hp"
        else "<p>Ketik NIM, lalu tempelkan kartu di kiosk. Foto boleh dilewati.</p>",
    )
    if device == "pc":
        body = body.replace(
            '<span class="reg-step__req">wajib</span>',
            '<span class="reg-step__req">opsional</span>',
        )
        body = re.sub(
            r'<p class="reg-photo__instruction" role="status">.*?</p>\s*<div class="form__actions">.*?</div>',
            '<p class="reg-photo__instruction" role="status">Perangkat ini tidak punya kamera. Foto boleh dilewati.</p>',
            body,
            flags=re.S,
        )
        card = (
            '<p role="status">Tekan Baca KTM, lalu minta mahasiswa menempelkan KTM ke pembaca di kiosk.</p>'
            '<div class="form__actions"><button type="button" class="btn btn--secondary">Baca KTM</button></div>'
        )
    else:
        body = re.sub(
            r'<p class="reg-photo__instruction" role="status">.*?</p>',
            '<p class="reg-photo__instruction" role="status">Tekan Ambil foto, lalu arahkan kamera HP ke wajah mahasiswa.</p>',
            body,
            flags=re.S,
        )
        card = (
            '<p role="status">Tempelkan KTM ke belakang HP ini, atau tekan Baca di kiosk dan tempelkan ke pembaca kiosk.</p>'
            '<div class="form__actions"><button type="button" class="btn btn--secondary">Baca dengan HP ini</button>'
            '<button type="button" class="btn btn--secondary">Baca di kiosk</button></div>'
            '<p class="field__hint">Baca dengan HP butuh Chrome di Android dengan NFC.</p>'
        )
    body = re.sub(
        r'<p role="status">Tekan Baca KTM, lalu tempelkan KTM ke pembaca.</p>\s*<div class="form__actions">.*?</div>',
        card,
        body,
        count=1,
        flags=re.S,
    )
    body = body.replace(' disabled="true"', ' disabled="disabled"')
    return body


def login_body(device):
    s = open(f"{S}/shot/KioskLogin.html").read()
    body = s[s.index('<div class="page login"') : s.rindex("</main>")]
    body = pmk.to_blobs(body)
    body = body.replace(
        '<a class="kback" href="#"><span aria-hidden="true">‹</span> Home</a>', ""
    )
    body = re.sub(
        r'<div class="brandbar__brand">.*?</div>',
        f'<div class="brandbar__brand kbrand"><img class="kbrand__logo" src="{pmk.ITB}" alt="Institut Teknologi Bandung">'
        f'<span class="kbrand__rule" aria-hidden="true"></span><img class="kbrand__logo" src="{pmk.TF}" alt="Teknik Fisika ITB">'
        '<span class="kbrand__text"><span>Lab Fabrikasi</span><span>TF ITB</span></span></div>',
        body,
        count=1,
        flags=re.S,
    )
    # Face login is kiosk-only (kiosk camera): PIN only here, typed on the device keyboard.
    body = re.sub(r'<section class="face-login".*?</section>', "", body, flags=re.S)
    body = re.sub(
        r'<input class="input input--pin"[^>]*>',
        '<input class="input input--pin" id="pin" name="pin" type="password" inputmode="numeric" maxlength="12" autocomplete="current-password">',
        body,
    )
    body = body.replace(
        "Ketuk kotak untuk mengetik PIN.",
        "Masuk dengan wajah hanya ada di layar kiosk.",
    )
    body = body.replace('style="height: 100%;"', "")
    return body


def write(name, title, inner, w, h):
    open(f"{P}/{name}.dc.html", "w").write(pmk.dc(title, inner, w, h))
    open(f"{S}/shot/{name}.html", "w").write(
        f'<!doctype html><html lang="id" data-variant="b"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width">{pmk.head_links()}</head><body>{pmk.to_file_urls(inner)}</body></html>'
    )


if __name__ == "__main__":
    what, device = sys.argv[1], sys.argv[2]
    name = ("PC" if device == "pc" else "HP") + (
        "Daftar" if what == "daftar" else "Login"
    )
    if what == "daftar":
        body = daftar_body(device)
        if device == "pc":
            hdr = open(
                f"{S}/shot/PCRingkasan.html"
            ).read()  # header markup already inlined by preview
            header = hdr[hdr.index("<header") : hdr.index("</header>") + 9].replace(
                'aria-current="page"', ""
            )
            header = pmk.to_blobs(header)
            # Static header here; the canvas file imports the shared KioskHeader instead.
            inner = f'<div class="app" style="width: 1440px;"><dc-import name="KioskHeader" page="Daftar mahasiswa" hint-size="1440px,72px"></dc-import><div id="banners"></div><main class="app-main">{body}</main></div>'
            write(name, "PC · Daftar mahasiswa", inner, 1440, 900)
        else:
            inner = pmk.phone("Main", "Daftar mahasiswa", body, name=name)
            write(name, "HP · Daftar mahasiswa", inner, 390, 844)
    else:
        body = login_body(device)
        style = ' style="width: 1440px;"' if device == "pc" else ""
        inner = f'<div class="app"{style}><div id="banners"></div><main class="app-main">{body}</main></div>'
        write(
            name,
            ("PC" if device == "pc" else "HP") + " · Login admin",
            inner,
            1440 if device == "pc" else 390,
            900 if device == "pc" else 844,
        )
    print(name)
