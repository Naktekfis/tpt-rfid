"""Static preview of a .dc.html artboard with the repo's real CSS, for headless Chrome screenshots."""
import os, re, sys, json
src, out, ctx_json = sys.argv[1], sys.argv[2], sys.argv[3]
ctx = json.loads(open(ctx_json).read()) if ctx_json != "-" else {}
REPO = "file:///home/ahmad/tpt-rfid/static"
S = os.path.dirname(os.path.abspath(__file__))  # holds proposal.css + kiosk-shell.css
BLOBS = {
 "58fd655799cd713a49a361742b66ed29": f"{REPO}/assets/Logo_ITB_white.png",
 "8f721171e2ef0f87ce3a3da17eb1be03": f"{REPO}/assets/Logo_Teknik_Fisika_white.png",
 "8f4608e672b9613282172bc04de2fbcb": f"{REPO}/assets/hero_itb.jpg",
 "72e77d581a30860e6cba3c5ac173bd39": f"{REPO}/assets/placeholder_profile.png",
}
s = open(src).read()
def imp(m):  # inline <dc-import name="X">: X's body rendered with ctx[X] (no JS runs here)
    f = os.path.join(os.path.dirname(src), m.group(1) + ".dc.html")
    b = open(f).read().split("<x-dc>")[1].split("</x-dc>")[0]
    return render(re.sub(r"<helmet>.*?</helmet>", "", b, flags=re.S), ctx.get(m.group(1), {}))
body = s.split("<x-dc>")[1].split("</x-dc>")[0]
helmet = "".join(re.findall(r"<helmet>(.*?)</helmet>", body, flags=re.S))  # artboard styles, after the CSS links
body = re.sub(r"<helmet>.*?</helmet>", "", body, flags=re.S)
kiosk = any(k in s for k in ("aaac7b5c1e6f3132e3f3a99a812cda78", "c994d9d54e8b66f7397ba7060b94eeca"))
def get(c, path):
    for p in path.split("."): c = c.get(p) if isinstance(c, dict) else None
    return c
def render(t, c):
    open_re = re.compile(r'<sc-for list="\{\{\s*([\w.]+)\s*\}\}" as="(\w+)"[^>]*>')
    while (m := open_re.search(t)):  # outermost first, matched by depth, so nested loops see their item
        depth, i = 1, m.end()
        while depth:
            o, c_ = t.find("<sc-for", i), t.find("</sc-for>", i)
            if o != -1 and o < c_: depth, i = depth + 1, o + 7
            else: depth, i = depth - 1, c_ + 9
        items = get(c, m.group(1)) or []
        inner = t[m.end():i - 9]
        t = t[:m.start()] + "".join(render(inner, dict(c, **{m.group(2): it})) for it in items) + t[i:]
    inner_if = re.compile(r'<sc-if value="\{\{\s*([\w.]+)\s*\}\}"[^>]*>((?:(?!<sc-if).)*?)</sc-if>', re.S)
    while inner_if.search(t):  # innermost first, so nested blocks pair up
        t = inner_if.sub(lambda m: m.group(2) if get(c, m.group(1)) else "", t)
    def hole(m):
        v = get(c, m.group(1))
        if v is None: return m.group(0)
        if v is True: return "true"
        if v is False: return ""
        return str(v)
    return re.sub(r"\{\{\s*([\w.]+)\s*\}\}", hole, t)
body = render(body, ctx)
body = re.sub(r'<dc-import name="(\w+)"[^>]*></dc-import>', imp, body)
for k, v in BLOBS.items(): body = body.replace(f"/_blob/{k}", v)
body = re.sub(r' (disabled|open|aria-current)="(false|)"', "", body)
body = re.sub(r' on[A-Z]\w*="[^"]*"', "", body)
css = ["tokens.css", "ui.css"] + (["kiosk.css"] if kiosk else ["pages.css", "phone-native.css"])
links = "".join(f'<link rel="stylesheet" href="{REPO}/css/{c}">' for c in css)
if kiosk: links += f'<link rel="stylesheet" href="file://{S}/kiosk-shell.css">'
if not kiosk: links += f'<link rel="stylesheet" href="file://{S}/proposal.css"><link rel="stylesheet" href="file://{S}/kiosk-shell.css">'
open(out, "w").write(f'<!doctype html><html lang="id" data-variant="b"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">{links}{helmet}</head><body>{body}</body></html>')
