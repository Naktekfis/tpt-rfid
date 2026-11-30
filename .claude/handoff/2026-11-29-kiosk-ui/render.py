import os, sys
os.environ.update(DATABASE_URL="sqlite://", FLASK_ENV="development", SECRET_KEY="x",
    RFID_READER_ENABLED="false", NFC_READER_ENABLED="false", CAMERA_ENABLED="false", LOAN_REMINDERS_ENABLED="false")
sys.path.insert(0, os.getcwd())
import app as m
from utils import db
out = sys.argv[1]
m.app.config["WTF_CSRF_ENABLED"] = False
with m.app.app_context():
    db.create_all()
    c = m.app.test_client()
    R = {"REMOTE_ADDR": "100.64.0.5"}
    open(f"{out}/login_kiosk.html","w").write(c.get("/admin/login").get_data(as_text=True))
    open(f"{out}/kiosk.html","w").write(c.get("/kiosk").get_data(as_text=True))
    with c.session_transaction() as s: s["admin_logged_in"] = True; s["admin_name"]="Admin"
    for name, path, env in [("register_kiosk","/admin/register",{}),("register_remote","/admin/register",R),("students","/admin/students",R)]:
        r = c.get(path, environ_base=env); print(name, r.status_code)
        open(f"{out}/{name}.html","w").write(r.get_data(as_text=True))
