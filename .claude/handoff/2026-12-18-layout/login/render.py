"""Dump real server-rendered pages (read-only GETs) for the mockups. usage: python render.py <outdir>"""
import os, sys
sys.path.insert(0, os.getcwd())
os.environ.setdefault("FLASK_ENV", "development")
import app as m
c = m.app.test_client()
ST, RM = {"REMOTE_ADDR": "127.0.0.1"}, {"REMOTE_ADDR": "10.0.0.9"}
for path, env, adm, out in [("/kiosk", ST, False, "station.html"), ("/admin/login", ST, False, "login-st.html"),
                            ("/admin/login", RM, False, "login-rm.html"), ("/admin", RM, True, "ringkasan-rm.html")]:
    with c.session_transaction(environ_base=env) as s:
        s.clear()
        if adm: s["admin_logged_in"] = True
    r = c.get(path, headers={"Accept": "text/html"}, environ_base=env)
    print(path, env["REMOTE_ADDR"], r.status_code, len(r.data))
    open(os.path.join(sys.argv[1], out), "wb").write(r.data)
