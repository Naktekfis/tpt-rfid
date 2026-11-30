import json, sys
page, open_ = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
G = [("Alat", ["Alat di rak", "Tambah alat"]), ("Mahasiswa", ["Mahasiswa", "Daftar mahasiswa"]), ("Lainnya", ["Riwayat", "Keamanan", "Perekaman UHF"])]
print(json.dumps({"KioskHeader": {"anyOpen": bool(open_), "menus": [
  {"label": g, "open": open_ == g, "cls": "knav__item" + (" is-current" if page in it else ""),
   "items": [{"label": p, "cur": "page" if p == page else False} for p in it]} for g, it in G]}}))
