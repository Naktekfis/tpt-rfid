import sys, os
sys.path.insert(0, os.getcwd())
os.environ.setdefault("FLASK_ENV","development")
import app as m
c = m.app.test_client()
with c.session_transaction() as s: s["admin_logged_in"] = True
for path, out in [("/admin/history","history.html"),("/admin","ringkasan.html")]:
    r = c.get(path, headers={"Accept":"text/html"})
    print(path, r.status_code)
    open(os.path.join(sys.argv[1], out),"wb").write(r.data)
