"""Bundle the repo CSS + proposal CSS into one file for the Design canvas.
Run from the repo root: python3 .claude/handoff/2026-11-29-kiosk-ui/build_css.py OUT.css [kiosk]
Font/hero blob ids belong to canvas https://claude.ai/artifact/GyhcoseShX5GSsFc6bXubH."""
import os, sys
H = os.path.dirname(os.path.abspath(__file__))
blob = {"../fonts/SourceSans3-Regular.woff2": "/_blob/cd7bfd3d7be5fe061d72b508a0138eff",
        "../fonts/SourceSans3-Semibold.woff2": "/_blob/98093f758538e666f479c24734150870",
        "../fonts/SourceSans3-Bold.woff2": "/_blob/f37196072d9bebbda697cf98423c5738",
        "../assets/hero_itb.jpg": "/_blob/8f4608e672b9613282172bc04de2fbcb"}
def load(n):
    s = open(f"static/css/{n}").read()
    for k, v in blob.items(): s = s.replace(k, v)
    return f"/* ===== static/css/{n} ===== */\n" + s
shell = open(f"{H}/kiosk-shell.css").read()
if len(sys.argv) > 2 and sys.argv[2] == "kiosk":
    parts = [load("tokens.css"), load("ui.css"), load("kiosk.css"), shell]
else:  # phone layout B is on for all admin pages: drop the html[data-variant] guard
    phone = load("phone-native.css").replace("html[data-variant] ", "html ").replace("html[data-variant]", "html")
    parts = [load("tokens.css"), load("ui.css"), load("pages.css"), phone, open(f"{H}/proposal.css").read(), shell]
open(sys.argv[1], "w").write("\n".join(parts))
