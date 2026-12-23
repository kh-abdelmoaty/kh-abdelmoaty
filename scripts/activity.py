#!/usr/bin/env python3
"""Render assets/activity.svg: an auto-sliding panel with three views of a
GitHub user's contribution calendar (monthly graph, 3D calendar, stats).

Run by .github/workflows/activity.yml once a day.
  python scripts/activity.py                     # fetch live data
  python scripts/activity.py --from-json d.json  # local test: {"YYYY-MM-DD": count}
"""
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.request

USER = os.environ.get("GH_USER", "kh-abdelmoaty")
OUT = os.environ.get("OUT", "assets/activity.svg")

MONO = "'SFMono-Regular',Consolas,'Liberation Mono','DejaVu Sans Mono',monospace"
SANS = "'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif"
BG, PANEL, BORDER = "#0d1117", "#161b22", "#30363d"
GREEN, BLUE = "#3fb950", "#58a6ff"
LV = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
W, H = 960, 440
T = 18  # seconds for one full rotation (3 slides x 6 s)


# ---------------------------------------------------------------- data
def fetch_graphql():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return None
    q = {"query": 'query{user(login:"%s"){contributionsCollection{contributionCalendar'
                  '{weeks{contributionDays{date contributionCount}}}}}}' % USER}
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps(q).encode(),
                                 {"Authorization": "bearer " + token, "User-Agent": "activity-svg"})
    with urllib.request.urlopen(req, timeout=30) as r:
        weeks = json.load(r)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def fetch_html():
    req = urllib.request.Request(f"https://github.com/users/{USER}/contributions",
                                 headers={"User-Agent": "activity-svg"})
    html = urllib.request.urlopen(req, timeout=30).read().decode()
    ids = dict(re.findall(r'data-date="(\d{4}-\d\d-\d\d)"[^>]*id="([^"]+)"', html))
    tips = dict((i, n) for i, n in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>(No|\d+) contribution', html))
    return {d: (0 if tips.get(i, "No") == "No" else int(tips[i])) for d, i in ids.items()}


def load():
    if "--from-json" in sys.argv:
        return json.load(open(sys.argv[sys.argv.index("--from-json") + 1]))
    for f in (fetch_graphql, fetch_html):
        try:
            d = f()
            if d:
                return d
        except Exception as e:  # keep going; fall back to the next source
            print(f"{f.__name__} failed: {e}", file=sys.stderr)
    sys.exit("could not load contribution data; keeping the previous image")


# ---------------------------------------------------------------- helpers
def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


def level(c):
    return 0 if c == 0 else 1 if c <= 1 else 2 if c <= 2 else 3 if c <= 3 else 4


def head(cmd, right):
    return (f'<text x="30" y="80" class="g">$</text><text x="50" y="80" class="w">{esc(cmd)}</text>'
            f'<text x="{W-30}" y="80" text-anchor="end" class="ax">{esc(right)}</text>')


# ---------------------------------------------------------------- slides
def slide_graph(days, end, static=False):
    months = []
    y, m = end.year, end.month
    for _ in range(12):
        months.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    months.reverse()
    vals = [sum(c for d, c in days if (d.year, d.month) == ym) for ym in months]
    X0, X1, Y0, Y1 = 80, 920, 130, 360
    mx = max(vals) or 1
    pts = [(X0 + i * (X1 - X0) / 11, Y1 - v / mx * (Y1 - Y0)) for i, v in enumerate(vals)]
    plen = sum(math.dist(pts[i], pts[i + 1]) for i in range(11))
    s = [head("git activity --monthly --last 12m", f"{sum(vals)} contributions")]
    for k in range(5):
        yy = Y1 - k * (Y1 - Y0) / 4
        s.append(f'<line x1="{X0}" x2="{X1}" y1="{yy:.0f}" y2="{yy:.0f}" stroke="#21262d"/>'
                 f'<text x="{X0-12}" y="{yy+4:.0f}" text-anchor="end" class="ax">{round(mx*k/4)}</text>')
    for (x, _), (yy, mm) in zip(pts, months):
        s.append(f'<text x="{x:.0f}" y="{Y1+24}" text-anchor="middle" class="ax">{dt.date(yy, mm, 1):%b}</text>')
    area = f"M{X0},{Y1} L" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + f" L{X1},{Y1} Z"
    a1 = "" if static else ' class="aA"'
    a2 = "" if static else f' class="lA" style="stroke-dasharray:{plen:.0f};--L:{plen:.0f}"'
    s.append(f'<path d="{area}" fill="url(#ar)"{a1}/>')
    s.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" '
             f'stroke="{GREEN}" stroke-width="3" stroke-linejoin="round"{a2}/>')
    for (x, y), v in zip(pts, vals):
        c = "" if static else ' class="aA"'
        s.append(f'<g{c}><circle cx="{x:.1f}" cy="{y:.1f}" r="{5 if v else 3}" fill="{BG}" '
                 f'stroke="{GREEN if v else BORDER}" stroke-width="2.5"/>'
                 + (f'<text x="{x:.1f}" y="{y-14:.1f}" text-anchor="middle" class="vl">{v}</text>' if v else "")
                 + "</g>")
    return "".join(s)


def slide_3d(days, total, active):
    S, ox, oy = 8.6, 190, 128
    s = [head("git contributions --3d", f"{total} contributions · {active} active days")]
    picks = []
    for i in sorted((i for i, (_, c) in enumerate(days) if c), key=lambda i: -days[i][1]):
        if all(abs(i - j) > 28 for j in picks) and len(picks) < 4:
            picks.append(i)
    for i in sorted(range(len(days)), key=lambda i: (i // 7 + i % 7)):
        d, c = days[i]
        cx, cy = i // 7, i % 7
        x, y = ox + (cx - cy) * S, oy + (cx + cy) * S * 0.5
        h = min(c, 12) * 12
        top = f"{x:.1f},{y-h:.1f} {x+S:.1f},{y+S/2-h:.1f} {x:.1f},{y+S-h:.1f} {x-S:.1f},{y+S/2-h:.1f}"
        if not c:
            s.append(f'<polygon points="{top}" fill="{PANEL}" stroke="{BG}" stroke-width=".6"/>')
            continue
        col = LV[level(c)]
        left = f"{x-S:.1f},{y+S/2-h:.1f} {x:.1f},{y+S-h:.1f} {x:.1f},{y+S:.1f} {x-S:.1f},{y+S/2:.1f}"
        right = f"{x:.1f},{y+S-h:.1f} {x+S:.1f},{y+S/2-h:.1f} {x+S:.1f},{y+S/2:.1f} {x:.1f},{y+S:.1f}"
        s.append(f'<g class="tB" style="transform-origin:{x:.1f}px {y+S:.1f}px">'
                 f'<polygon points="{left}" fill="{col}" opacity=".7"/><polygon points="{right}" fill="{col}" opacity=".5"/>'
                 f'<polygon points="{top}" fill="{col}"/></g>')
        if i in picks:
            s.append(f'<g class="aB"><line x1="{x:.1f}" y1="{y-h-4:.1f}" x2="{x:.1f}" y2="{y-h-24:.1f}" stroke="{BORDER}"/>'
                     f'<text x="{x:.1f}" y="{y-h-30:.1f}" text-anchor="middle" class="tg">{d:%b %d} · {c}</text></g>')
    return "".join(s)


def slide_stats(days, end, total, active):
    busiest = max(days, key=lambda x: x[1])
    month = sum(c for d, c in days if (d.year, d.month) == (end.year, end.month))
    longest = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        longest = max(longest, run)
    cards = [("TOTAL", str(total), "contributions · last year"),
             ("ACTIVE DAYS", str(active), f"longest streak: {longest} day{'s' * (longest != 1)}"),
             ("BUSIEST DAY", f"{busiest[0]:%b %d}" if busiest[1] else "—", f"{busiest[1]} contributions"),
             ("THIS MONTH", str(month), f"contributions in {end:%B}")]
    s = [head("git stats --year", f"as of {end:%b %d, %Y}")]
    cw = (W - 60 - 48) / 4
    for i, (a, b, c) in enumerate(cards):
        x = 30 + i * (cw + 16)
        s.append(f'<g class="aC"><rect x="{x:.0f}" y="108" width="{cw:.0f}" height="110" rx="10" fill="{PANEL}" stroke="{BORDER}"/>'
                 f'<text x="{x+18:.0f}" y="136" class="lb">{a}</text><text x="{x+18:.0f}" y="180" class="big">{esc(b)}</text>'
                 f'<text x="{x+18:.0f}" y="202" class="sm">{esc(c)}</text></g>')
    for i, (d, c) in enumerate(days):
        x, y = 30 + (i // 7) * 16.9, 252 + (i % 7) * 15
        s.append(f'<rect x="{x:.1f}" y="{y}" width="12.5" height="12" rx="2.5" fill="{LV[level(c)]}"'
                 + (' class="hot"' if c else "") + "/>")
    s.append(f'<text x="30" y="{252+7*15+18}" class="ax">{days[0][0]:%b %Y}</text>'
             f'<text x="{W-30}" y="{252+7*15+18}" text-anchor="end" class="ax">{end:%b %Y}</text>')
    return "".join(s)


# ---------------------------------------------------------------- assemble
def build(data):
    end = max(dt.date.fromisoformat(k) for k in data)
    end = max(end, dt.date.today()) if "--from-json" not in sys.argv else end
    start = end - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    days, d = [], start
    while d <= end:
        days.append((d, int(data.get(d.isoformat(), 0))))
        d += dt.timedelta(days=1)
    total, active = sum(c for _, c in days), sum(1 for _, c in days if c)

    slides = [slide_graph(days, end), slide_3d(days, total, active),
              slide_stats(days, end, total, active), slide_graph(days, end, static=True)]
    track = "".join(f'<g transform="translate({i*W} 0)">{sl}</g>' for i, sl in enumerate(slides))
    dots = "".join(f'<circle cx="{W/2-24+i*24}" cy="{H-22}" r="5" class="d{i}"/>' for i in range(3))
    cy = H - 22
    arrow = lambda x, d: (f'<g class="arr"><circle cx="{x}" cy="{cy}" r="13" fill="{PANEL}" stroke="{BORDER}"/>'
                          f'<path d="M{x+3*d} {cy-6} l{-6*d} 6 {6*d} 6" fill="none" stroke="#9198a1" '
                          f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g>')
    css = f"""
text{{font:15px {MONO}}} .w{{fill:#e6edf3}} .g{{fill:{GREEN}}} .ax{{font-size:12px;fill:#6e7681}}
.vl{{font-size:13px;font-weight:700;fill:{GREEN}}} .tg{{font-size:11.5px;font-weight:700;fill:#e6edf3}}
.lb{{font-size:11.5px;font-weight:700;fill:#8b949e;letter-spacing:1px}} .big{{font:800 34px {SANS};fill:#e6edf3}} .sm{{font-size:12px;fill:#8b949e}}
.trk{{animation:slide {T}s infinite}}
@keyframes slide{{0%,30%{{transform:translateX(0)}}33.3%,63.3%{{transform:translateX(-{W}px)}}66.6%,96.6%{{transform:translateX(-{2*W}px)}}100%{{transform:translateX(-{3*W}px)}}}}
.lA{{animation:lA {T}s infinite}} @keyframes lA{{0%,2%{{stroke-dashoffset:var(--L)}}12%,100%{{stroke-dashoffset:0}}}}
.aA{{animation:aA {T}s infinite}} @keyframes aA{{0%,9%{{opacity:0}}13%,100%{{opacity:1}}}}
.tB{{transform:scaleY(0);animation:tB {T}s infinite}} @keyframes tB{{0%,34%{{transform:scaleY(0)}}41%,100%{{transform:scaleY(1)}}}}
.aB{{animation:aB {T}s infinite}} @keyframes aB{{0%,40%{{opacity:0}}44%,100%{{opacity:1}}}}
.aC{{animation:aC {T}s infinite}} @keyframes aC{{0%,67%{{opacity:0}}71%,100%{{opacity:1}}}}
.hot{{animation:hot 2s ease-in-out infinite}} @keyframes hot{{50%{{opacity:.55}}}}
.d0,.d1,.d2{{fill:{BORDER}}}
.d0{{animation:d0 {T}s infinite}} @keyframes d0{{0%,31%{{fill:{GREEN}}}33.3%,97%{{fill:{BORDER}}}100%{{fill:{GREEN}}}}}
.d1{{animation:d1 {T}s infinite}} @keyframes d1{{0%,31%{{fill:{BORDER}}}33.3%,64%{{fill:{GREEN}}}66.6%,100%{{fill:{BORDER}}}}}
.d2{{animation:d2 {T}s infinite}} @keyframes d2{{0%,64%{{fill:{BORDER}}}66.6%,97%{{fill:{GREEN}}}100%{{fill:{BORDER}}}}}
.arr{{opacity:.85}}"""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xml:space="preserve" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<!-- generated by scripts/activity.py on {dt.date.today()} -->
<defs><linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GREEN}" stop-opacity=".35"/><stop offset="1" stop-color="{GREEN}" stop-opacity="0"/></linearGradient>
<clipPath id="vp"><rect x="0" y="37" width="{W}" height="{H-37}"/></clipPath><style>{css}</style></defs>
<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="12" fill="{BG}" stroke="{BORDER}"/>
<path d="M.5 12.5A12 12 0 0 1 12.5 .5H{W-12.5}A12 12 0 0 1 {W-.5} 12.5V36H.5Z" fill="{PANEL}"/><line x1="0" y1="36" x2="{W}" y2="36" stroke="{BORDER}"/>
<circle cx="22" cy="18" r="6" fill="#ff5f56"/><circle cx="42" cy="18" r="6" fill="#ffbd2e"/><circle cx="62" cy="18" r="6" fill="#27c93f"/>
<text x="{W/2}" y="23" text-anchor="middle" style="font:12.5px {MONO};fill:#8b949e">khaled@devops: ~/activity</text>
<g clip-path="url(#vp)"><g class="trk">{track}</g></g>
{arrow(W/2-60, 1)}{arrow(W/2+60, -1)}{dots}
</svg>'''


if __name__ == "__main__":
    svg = build(load())
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    open(OUT, "w").write(svg)
    print("wrote", OUT)
