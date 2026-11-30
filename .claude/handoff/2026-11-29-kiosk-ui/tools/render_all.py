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
    with c.session_transaction() as s: s["admin_logged_in"] = True; s["admin_name"]="Admin"
    for name, path in [("welcome","/admin"),("monitor","/admin/monitor"),("students","/admin/students"),("history","/admin/history"),("security","/admin/security"),("input_tool","/admin/input_tool"),("uhf","/admin/uhf-recording")]:
        r = c.get(path); print(name, r.status_code)
        open(f"{out}/{name}.html","w").write(r.get_data(as_text=True))
