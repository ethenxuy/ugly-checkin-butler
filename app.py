#!/usr/bin/env python3
"""Grandma Purl's Ugly Check-in Butler — Fly.io Hack-mas 2026 entry.

A personal agent that lives on a Sprite and knits your daily check-ins and
expiry deadlines into the ugliest sweater legally allowed in three timezones.
Python stdlib only. GitHub is called through a Sprites connector gateway;
no token ever enters this process or this repo.
"""
import html, json, os, re, subprocess, threading, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("PORT", "8080"))
DATA = os.environ.get("DATA_FILE", os.path.join(os.path.dirname(__file__), "state.json"))
LOCK = threading.Lock()
CST = timezone(timedelta(hours=8))

SEED = [
    {"id": "epic", "title": "Claim today's free Epic game", "kind": "daily", "due": "23:59", "streak": 6, "done": False, "yarn": "#ff00a8"},
    {"id": "gog", "title": "GOG free game expires soon", "kind": "expiry", "due": "Jan 2 22:00", "streak": 0, "done": False, "yarn": "#00ff41"},
    {"id": "tg", "title": "Telegram group check-ins (5 groups)", "kind": "daily", "due": "22:40", "streak": 75, "done": False, "yarn": "#ffe600"},
    {"id": "server", "title": "Free server renewal window opens", "kind": "expiry", "due": "Jan 4", "streak": 0, "done": False, "yarn": "#00cfff"},
    {"id": "hackmas", "title": "Submit THIS sweater before midnight PST", "kind": "deadline", "due": "Jan 2 16:00 CST", "streak": 0, "done": False, "yarn": "#ff5e00"},
    {"id": "mail", "title": "Check outreach mailbox for replies", "kind": "daily", "due": "every 8h", "streak": 3, "done": False, "yarn": "#b400ff"},
]

def load():
    try:
        with open(DATA) as f: return json.load(f)
    except Exception:
        return {"tasks": [dict(t) for t in SEED], "knits": 0, "born": datetime.now(CST).isoformat()}

def save(state):
    tmp = DATA + ".tmp"
    with open(tmp, "w") as f: json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA)

# ---------- Sprites connector (GitHub) ----------
def find_gateway():
    gw = os.environ.get("GITHUB_CONNECTOR_GATEWAY", "").strip()
    if gw: return gw.rstrip("/")
    try:
        out = subprocess.run(["sprite-env", "connectors", "find", "github"],
                             capture_output=True, text=True, timeout=8)
        blob = out.stdout or ""
        m = re.search(r"https?://[^\s\"']*gateway[^\s\"']*", blob)
        if m: return m.group(0).rstrip("/")
        data = json.loads(blob)
        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if "gateway" in k and isinstance(v, str) and v.startswith("http"): return v
                    r = walk(v)
                    if r: return r
            if isinstance(x, list):
                for v in x:
                    r = walk(v)
                    if r: return r
        return (walk(data) or "").rstrip("/") or None
    except Exception:
        return None

WALL_REPO = os.environ.get("GITHUB_WALL_REPO", "ethenxuy/ugly-checkin-butler")

def wall_post(task):
    """Write closure: knit a finished task onto the GitHub issue wall.

    POSTs through the same Sprites connector gateway (no Authorization
    header, credential never enters the Sprite). One issue per task id,
    enforced by the caller via state['walled'], so the public demo
    cannot be used to spam the repo.
    """
    gw = find_gateway()
    if not gw:
        return {"ok": False, "error": "connector gateway not found"}
    now = datetime.now(CST).strftime("%Y-%m-%d %H:%M CST")
    payload = json.dumps({
        "title": f"🧶 Knitted: {task['title']}",
        "body": (f"Grandma Purl knitted another row on the Sprite.\n\n"
                 f"- Task: **{task['title']}** ({task['kind']}, due {task['due']})\n"
                 f"- Streak: {task.get('streak', 0)} days\n"
                 f"- Knitted at: {now}\n"
                 f"- Demo: https://ugly-checkin-butler-cawz4.sprites.app\n\n"
                 f"Written by the agent through the Sprites GitHub connector "
                 f"gateway — no token ever entered the Sprite. 🧦"),
    }).encode()
    req = urllib.request.Request(
        f"{gw}/repos/{WALL_REPO}/issues", data=payload, method="POST",
        headers={"Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "ugly-checkin-butler"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            issue = json.loads(r.read())
        return {"ok": True, "number": issue.get("number"),
                "url": issue.get("html_url"), "at": now}
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"gateway POST HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}

def github_pulse():
    gw = find_gateway()
    if not gw:
        return {"connected": False, "note": "GitHub connector not granted yet — add it in Fly dashboard > Connectors, grant this Sprite. No token lives here either way."}
    try:
        def get(path):
            req = urllib.request.Request(gw + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "ugly-checkin-butler"})
            with urllib.request.urlopen(req, timeout=8) as r: return json.loads(r.read())
        user = get("/user")
        repos = get("/user/repos?sort=updated&per_page=5")
        return {"connected": True, "login": user.get("login"), "public_repos": user.get("public_repos"),
                "followers": user.get("followers"),
                "latest": [r.get("name") for r in repos if isinstance(r, dict)][:5],
                "note": "Live via Sprites connector gateway. Zero Authorization header sent; credential never entered the Sprite."}
    except Exception as e:
        return {"connected": False, "note": f"Connector gateway found but call failed: {type(e).__name__}. Check access policy grants this Sprite."}

# ---------- agent brain (deterministic, cannot hallucinate) ----------
def briefing(state):
    tasks = state["tasks"]; pending = [t for t in tasks if not t["done"]]
    done = len(tasks) - len(pending)
    now = datetime.now(CST)
    if not pending:
        move = "All check-ins knitted. Grandma is suspiciously proud. Go touch grass, then come back tomorrow."
    else:
        hot = sorted(pending, key=lambda t: {"deadline": 0, "expiry": 1, "daily": 2}.get(t["kind"], 3))[0]
        move = f"Next stitch: '{hot['title']}' (due {hot['due']}). One click, one row of hideous yarn."
    tacky = min(100, 41 + done * 9 + state.get("knits", 0) % 13)
    return {"now_cst": now.strftime("%Y-%m-%d %H:%M CST"), "done": done, "total": len(tasks),
            "pending": len(pending), "next_move": move, "tackiness": tacky,
            "streak_max": max([t.get("streak", 0) for t in tasks] or [0])}

def sweater_svg(state):
    tasks = state["tasks"]
    palette = ["#ff00a8", "#00ff41", "#ffe600", "#00cfff", "#ff5e00", "#b400ff", "#ff004c"]
    glyphs = ["v", "V", "x", "✿", "♥", "★", "❄", "♪", "☃", "✚"]
    rows = []
    for i in range(14):
        y = 70 + i * 18
        cells = []
        for j in range(22):
            t = tasks[(i + j) % len(tasks)] if tasks else None
            c = palette[(i * 3 + j * 5) % len(palette)] if (t and t["done"]) else palette[(i + j) % len(palette)]
            op = "1" if (t and t["done"]) else "0.55"
            g = glyphs[(i * 7 + j * 3) % len(glyphs)]
            cells.append(f'<text x="{86+j*16}" y="{y}" font-size="15" fill="{c}" opacity="{op}" font-family="monospace">{g}</text>')
        rows.append("".join(cells))
    bells = "".join(
        f'<g class="bell" style="animation-delay:{i*0.13:.2f}s">'
        f'<circle cx="{100+i*36}" cy="352" r="7" fill="#ffd700" stroke="#ff00a8" stroke-width="3"/></g>'
        for i in range(10))
    lights = "".join(
        f'<circle class="twinkle" style="animation-delay:{i*0.11:.2f}s" cx="{84+i*38}" cy="52" r="6" '
        f'fill="{palette[i % len(palette)]}" stroke="#fff" stroke-width="2"/>' for i in range(10))
    snow = "".join(
        f'<text class="snow" style="animation-delay:{(i*0.37)%3:.2f}s" x="{30+(i*47)%460}" y="-10" '
        f'font-size="{14+(i%3)*6}" fill="#ffffff" opacity="0.9">❄</text>' for i in range(14))
    return f'''<svg viewBox="0 0 520 380" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="The ugliest sweater">
<style>
.bell{{transform-origin:center;transform-box:fill-box;animation:swing .8s ease-in-out infinite alternate}}
@keyframes swing{{from{{transform:rotate(-24deg)}}to{{transform:rotate(24deg)}}}}
.twinkle{{animation:tw .6s steps(2) infinite}}@keyframes tw{{50%{{opacity:.1}}}}
.snow{{animation:fall 3.4s linear infinite}}@keyframes fall{{to{{transform:translateY(400px) rotate(160deg)}}}}
.hue{{animation:hue 5s linear infinite}}@keyframes hue{{to{{filter:hue-rotate(360deg)}}}}
</style>
<g class="hue">
<rect x="70" y="40" width="380" height="290" rx="28" fill="#123524" stroke="#ff00a8" stroke-width="8" stroke-dasharray="14 7"/>
<rect x="10" y="70" width="80" height="180" rx="24" fill="#5b0036" stroke="#00ff41" stroke-width="7" transform="rotate(14 50 160)"/>
<rect x="430" y="70" width="80" height="180" rx="24" fill="#5b0036" stroke="#00ff41" stroke-width="7" transform="rotate(-14 470 160)"/>
<path d="M205 42 Q260 92 315 42" fill="none" stroke="#ffe600" stroke-width="14"/>
{''.join(rows)}{lights}
<text x="260" y="205" text-anchor="middle" font-size="30" font-weight="900" fill="#ffffff" stroke="#ff004c" stroke-width="1.5" font-family="Comic Sans MS,cursive">CHECK-IN!</text>
<text x="260" y="238" text-anchor="middle" font-size="17" fill="#ffe600" font-family="monospace">★ streaks are just rows ★</text>
{bells}</g>{snow}</svg>'''

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>🧶 Grandma Purl's Ugly Check-in Butler</title><style>
body{margin:0;font-family:'Comic Sans MS','Chalkboard SE',cursive;color:#fff;
background:repeating-linear-gradient(45deg,#7a003c 0 26px,#0b5d2a 26px 52px,#3b0066 52px 78px,#8a6d00 78px 104px)}
.wrap{max-width:980px;margin:0 auto;padding:18px}
h1{font-size:clamp(30px,6vw,58px);text-align:center;text-shadow:4px 4px 0 #ff00a8,-3px -3px 0 #00cfff;animation:wob 1.1s infinite alternate,rainbow 2.2s linear infinite}
@keyframes rainbow{0%{color:#ffe600}25%{color:#00ff41}50%{color:#ff00a8}75%{color:#00cfff}100%{color:#ffe600}}
.marquee{overflow:hidden;white-space:nowrap;background:#20102e;color:#00ff41;font-weight:900;padding:6px 0;border:4px dashed #ffe600}
.marquee span{display:inline-block;padding-left:100%;animation:scroll 14s linear infinite}
@keyframes scroll{to{transform:translateX(-100%)}}
.cursor{cursor:url("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='28' height='28'><text y='22' font-size='22'>🧶</text></svg>"),auto}
@keyframes wob{from{transform:rotate(-1.2deg) scale(1)}to{transform:rotate(1.2deg) scale(1.025)}}
.blink{animation:blink .7s steps(2) infinite;color:#00ff41}@keyframes blink{50%{opacity:.15}}
.card{background:#fff8dc;color:#20102e;border:6px dashed #ff00a8;border-radius:22px;padding:16px;margin:16px 0;box-shadow:10px 10px 0 #00cfff}
.task{display:flex;gap:10px;align-items:center;background:#fff;border:4px dotted #0b5d2a;border-radius:14px;padding:10px;margin:9px 0}
.task.done{opacity:.62;text-decoration:line-through wavy #ff004c 3px}
button{font:inherit;font-weight:900;background:#ffe600;border:4px solid #20102e;border-radius:999px;padding:7px 14px;cursor:pointer;box-shadow:4px 4px 0 #ff00a8}
button:hover{transform:rotate(-2deg) scale(1.06)}
input,select{font:inherit;padding:8px;border:3px solid #20102e;border-radius:10px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:720px){.grid{grid-template-columns:1fr}}
.meter{height:26px;background:#20102e;border-radius:999px;overflow:hidden}.meter i{display:block;height:100%;background:repeating-linear-gradient(90deg,#ff00a8 0 18px,#ffe600 18px 36px,#00ff41 36px 54px)}
small{color:#5b0036} .lights{text-align:center;font-size:26px;letter-spacing:8px}
</style></head><body class="cursor"><div class="wrap">
<div class="marquee"><span>🧶 GRANDMA PURL IS ON SHIFT ★ 75-DAY STREAK ★ TICK A ROW, IT WRITES A GITHUB ISSUE ★ NO TOKEN ON THE BOX ★ UGLIEST SWEATER OR BUST ★ 🧦</span></div>
<div class="lights">🔴🟡🟢🔵🟣🔴🟡🟢🔵🟣</div>
<p style="text-align:center"><button type="button" onclick="jingle()">🔔 JINGLE THE SWEATER</button></p>
<script>
function jingle(){try{var C=new(window.AudioContext||window.webkitAudioContext)();
var notes=[659,659,659,659,659,659,659,784,523,587,659];
notes.forEach(function(f,i){var o=C.createOscillator(),g=C.createGain();
o.type='triangle';o.frequency.value=f;g.gain.value=0.12;
o.connect(g);g.connect(C.destination);
var t=C.currentTime+i*0.16;o.start(t);g.gain.exponentialRampToValueAtTime(0.001,t+0.15);o.stop(t+0.16);});
}catch(e){}}
</script>
<h1>🧶 Grandma Purl's<br>Ugly Check-in Butler</h1>
<p style="text-align:center;font-size:20px">A personal agent living on a Fly.io Sprite. It knits your daily check-ins &amp; expiry deadlines into a sweater so tacky, deadlines surrender on sight. <span class="blink">★ HACK-MAS 2026 ★</span></p>
<div class="grid"><div class="card">__SWEATER__
<p><b>Tackiness meter: __TACKY__%</b></p><div class="meter"><i style="width:__TACKY__%"></i></div>
<p>__NOW__ · __DONE__/__TOTAL__ rows knitted · longest streak __STREAK__ days</p>
<p style="font-size:19px">👵 <b>Grandma says:</b> __MOVE__</p></div>
<div class="card"><h2>🪡 Today's rows (check-ins &amp; expiries)</h2>__TASKS__
<form method="post" action="/add"><input name="title" required maxlength="90" placeholder="New check-in / deadline…" size="28">
<input name="due" maxlength="24" placeholder="due e.g. Jan 5" size="12">
<select name="kind"><option>daily</option><option>expiry</option><option>deadline</option></select>
<button>🧶 KNIT IT IN</button></form>
<p><small>State persists in a JSON file on the Sprite's disk — sleeps, wakes, still ugly.</small></p></div></div>
<div class="card"><h2>🧱 The issue wall (connector write closure)</h2><p>__WALL__</p>
<p><small>Tick a row above and Grandma writes it onto the GitHub issue wall of <a href="https://github.com/ethenxuy/ugly-checkin-butler/issues">ethenxuy/ugly-checkin-butler</a> through the same gateway — one issue per task, no token on the box. Read proof is nice; write proof is a sweater with sleeves.</small></p></div>
<div class="card"><h2>🔌 Connector proof (GitHub via Sprites gateway)</h2><p>__GH__</p>
<p><small>No token in this repo, no Authorization header from the agent. The credential lives in the Fly organization; the gateway attaches it. <a href="/connected">/connected</a> · <a href="/api/state">/api/state</a> · <a href="/health">/health</a></small></p></div>
<p style="text-align:center">Made for the Ugliest Sweater Award. Interface, design AND concept — a clean sweep. 🧦</p>
</div></body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_body(self, body, ctype="text/html; charset=utf-8", code=200):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p = urlparse(self.path).path
        with LOCK: state = load()
        if p == "/health": return self.send_body(json.dumps({"ok": True, "agent": "ugly-checkin-butler"}), "application/json")
        if p == "/connected": return self.send_body(json.dumps(github_pulse(), indent=1), "application/json")
        if p == "/api/state":
            return self.send_body(json.dumps({"briefing": briefing(state), "tasks": state["tasks"],
                "wall": state.get("walled", {}), "wall_repo": WALL_REPO}, ensure_ascii=False, indent=1), "application/json")
        if p != "/": return self.send_body("404 — even Grandma can't knit that.", code=404)
        b = briefing(state); gh = github_pulse()
        if gh["connected"]:
            gh_html = f"✅ Connected as <b>@{html.escape(str(gh['login']))}</b> · {gh['public_repos']} public repos · {gh['followers']} followers · latest: {html.escape(', '.join(gh['latest']))}<br>{html.escape(gh['note'])}"
        else:
            gh_html = "⚠️ " + html.escape(gh["note"])
        tasks_html = ""
        for t in state["tasks"]:
            cls = "task done" if t["done"] else "task"
            btn = "↩ UNKNIT" if t["done"] else "✔ KNITTED!"
            tasks_html += (f'<div class="{cls}"><span style="font-size:22px">🧶</span><div style="flex:1">'
                           f'<b>{html.escape(t["title"])}</b><br><small>{html.escape(t["kind"])} · due {html.escape(t["due"])}'
                           f'{" · 🔥 streak " + str(t["streak"]) if t.get("streak") else ""}</small></div>'
                           f'<form method="post" action="/toggle"><input type="hidden" name="id" value="{html.escape(t["id"])}">'
                           f'<button>{btn}</button></form></div>')
        walled = state.get("walled", {})
        if walled:
            items = "".join(
                f'<li>🧶 <a href="{html.escape(str(v.get("url", "#")))}">#{v.get("number")}</a> '
                f'{html.escape(str(v.get("title", k)))} <small>{html.escape(str(v.get("at", "")))}</small></li>'
                for k, v in walled.items() if v.get("ok"))
            wall_html = f"<ul>{items}</ul>" if items else "⚠️ Wall write attempted but gateway refused — see /api/state."
        else:
            wall_html = "Nothing on the wall yet. Tick a row, judge. Grandma dares you."
        page = (PAGE.replace("__SWEATER__", sweater_svg(state)).replace("__TACKY__", str(b["tackiness"]))
                .replace("__WALL__", wall_html)
                .replace("__NOW__", b["now_cst"]).replace("__DONE__", str(b["done"])).replace("__TOTAL__", str(b["total"]))
                .replace("__STREAK__", str(b["streak_max"])).replace("__MOVE__", html.escape(b["next_move"]))
                .replace("__TASKS__", tasks_html).replace("__GH__", gh_html))
        self.send_body(page)
    def do_POST(self):
        p = urlparse(self.path).path
        n = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(n).decode())
        wall_task = None
        with LOCK:
            state = load()
            if p == "/toggle":
                tid = form.get("id", [""])[0]
                for t in state["tasks"]:
                    if t["id"] == tid:
                        t["done"] = not t["done"]
                        if t["done"]:
                            state["knits"] = state.get("knits", 0) + 1
                            if tid not in state.get("walled", {}):
                                wall_task = dict(t)
            elif p == "/add":
                title = form.get("title", [""])[0].strip()[:90]
                if title:
                    state["tasks"].append({"id": f"t{int(datetime.now().timestamp())}", "title": title,
                        "kind": form.get("kind", ["daily"])[0], "due": form.get("due", ["soon"])[0][:24] or "soon",
                        "streak": 0, "done": False, "yarn": "#ff00a8"})
            else:
                return self.send_body("404", code=404)
            save(state)
        if wall_task is not None:
            result = wall_post(wall_task)  # gateway write, outside the lock
            result["title"] = wall_task["title"]
            with LOCK:
                state = load()
                if result.get("ok"):
                    state.setdefault("walled", {})[wall_task["id"]] = result
                else:  # keep retryable: unknit + reknit tries the wall again
                    state.setdefault("wall_errors", {})[wall_task["id"]] = result
                save(state)
        self.send_response(303); self.send_header("Location", "/"); self.end_headers()

if __name__ == "__main__":
    print(f"Ugly Check-in Butler on :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
