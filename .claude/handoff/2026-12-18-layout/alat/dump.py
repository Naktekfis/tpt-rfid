"""Dump server-rendered admin pages (station + remote) with the Flask test client; in-memory DB, mocks."""
import os, sys
os.environ.update(DATABASE_URL="sqlite://", FLASK_ENV="development", SECRET_KEY="mock",
    RFID_READER_ENABLED="false", NFC_READER_ENABLED="false", CAMERA_ENABLED="false",
    LOAN_REMINDERS_ENABLED="false", FACE_LOGIN_ENABLED="false")
sys.path.insert(0, os.getcwd())
import app as m
out = sys.argv[1]
c = m.app.test_client()
with c.session_transaction() as s:
    s["admin_logged_in"] = True
for path, name in [("/admin", "ringkasan"), ("/admin/monitor", "alat"), ("/admin/analytics", "analitik"), ("/admin/security", "keamanan")]:
    for mode, kw in [("st", {"environ_base": {"REMOTE_ADDR": "127.0.0.1"}}), ("pc", {"headers": {"X-Forwarded-For": "10.0.0.9"}, "environ_base": {"REMOTE_ADDR": "127.0.0.1"}})]:
        r = c.get(path, **kw)
        print(path, mode, r.status_code, len(r.data))
        open(os.path.join(out, f"{name}-{mode}.html"), "wb").write(r.data)
os._exit(0)
