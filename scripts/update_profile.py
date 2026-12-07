import json
import math
import os
import urllib.request
from collections import Counter
from datetime import datetime, timezone

USERNAME = "Dev-VardhanX"
ROOT_DIR = os.path.dirname(os.path.dirname(__file__))
OUT_SVG = os.path.join(ROOT_DIR, "assets", "telemetry.svg")

FONT = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def fetch_json(url: str) -> dict | list:
    headers = {
        "User-Agent": f"{USERNAME}-telemetry",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_telemetry_svg(user: dict, repos: list) -> str:
    w, h = 900, 310
    public_repos = [r for r in repos if not r.get("fork")]
    repo_count = user.get("public_repos", len(public_repos))
    total_stars = sum(r.get("stargazers_count", 0) for r in public_repos)

    lang_counts = Counter(r.get("language") or "Other" for r in public_repos)
    total_lang = sum(lang_counts.values()) or 1
    named = [(k, v) for k, v in lang_counts.most_common() if k != "Other"]
    top_langs = named[:4]
    other_cnt = lang_counts.get("Other", 0) + sum(v for _, v in named[4:])
    if other_cnt:
        top_langs.append(("Other", other_cnt))

    parts = [
        f'<rect width="{w}" height="{h}" rx="14" fill="#080808" stroke="#262626" stroke-width="1.5"/>',
        '<defs>',
        '  <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">',
        '    <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.24"/>',
        '    <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.0"/>',
        '  </linearGradient>',
        '</defs>',
        '<line x1="365" y1="24" x2="365" y2="286" stroke="#1C1C1C" stroke-width="1.2" stroke-dasharray="4,4"/>',
    ]

    # --- LEFT PANEL: 6-Axis Monochrome Radar Chart ---
    cx, cy, max_r = 182.0, 166.0, 92.0
    parts.append(f'<text x="32" y="38" font-family="{MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="#737373">01 / DOMAIN RADAR</text>')

    axes = [
        ("Android", 0.95),
        ("AI / CV", 0.90),
        ("Backend", 0.82),
        ("Web / 3D", 0.86),
        ("Supabase", 0.88),
        ("DSA", 0.80),
    ]
    n = len(axes)
    # Concentric hex rings
    for ring in (0.25, 0.50, 0.75, 1.0):
        r = max_r * ring
        ring_pts = []
        for i in range(n):
            ang = -math.pi / 2 + i * (2 * math.pi / n)
            ring_pts.append(f"{cx + r * math.cos(ang):.1f},{cy + r * math.sin(ang):.1f}")
        parts.append(f'<polygon points="{" ".join(ring_pts)}" fill="none" stroke="#1E1E1E" stroke-width="1"/>')

    # Axis spokes + labels
    poly_pts = []
    nodes = []
    for i, (label, val) in enumerate(axes):
        ang = -math.pi / 2 + i * (2 * math.pi / n)
        ex, ey = cx + max_r * math.cos(ang), cy + max_r * math.sin(ang)
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#1E1E1E" stroke-width="1"/>')

        lx = cx + (max_r + 22) * math.cos(ang)
        ly = cy + (max_r + 18) * math.sin(ang) + 4
        anchor = "middle"
        if math.cos(ang) > 0.25:
            anchor = "start"
            lx -= 4
        elif math.cos(ang) < -0.25:
            anchor = "end"
            lx += 4
        parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-family="{MONO}" font-size="10.5" font-weight="600" fill="#D4D4D4" text-anchor="{anchor}">{label}</text>')

        vx, vy = cx + (max_r * val) * math.cos(ang), cy + (max_r * val) * math.sin(ang)
        poly_pts.append(f"{vx:.1f},{vy:.1f}")
        nodes.append((vx, vy))

    parts.append(f'<polygon points="{" ".join(poly_pts)}" fill="#FFFFFF" fill-opacity="0.10" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/>')
    for vx, vy in nodes:
        parts.append(f'<circle cx="{vx:.1f}" cy="{vy:.1f}" r="3.4" fill="#FFFFFF" stroke="#080808" stroke-width="1.2"/>')

    # --- RIGHT TOP: Live Monochrome Language Distribution ---
    parts.append(f'<text x="398" y="38" font-family="{MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="#737373">02 / LIVE LANGUAGE DISTRIBUTION</text>')
    parts.append(f'<text x="868" y="38" font-family="{MONO}" font-size="10.5" fill="#737373" text-anchor="end">{repo_count} REPOS · {total_stars} STARS</text>')

    shades = ["#FFFFFF", "#CCCCCC", "#999999", "#6E6E6E", "#4A4A4A"]
    bar_x, bar_w, y0 = 492, 290, 60
    for idx, (lname, cnt) in enumerate(top_langs):
        pct = (cnt / total_lang) * 100.0
        fill_w = max(8.0, (pct / 100.0) * bar_w)
        yy = y0 + idx * 24
        parts.append(f'<text x="398" y="{yy + 10}" font-family="{MONO}" font-size="11" font-weight="600" fill="#E5E5E5">{lname}</text>')
        parts.append(f'<rect x="{bar_x}" y="{yy}" width="{bar_w}" height="12" rx="3" fill="#141414"/>')
        parts.append(f'<rect x="{bar_x}" y="{yy}" width="{fill_w:.1f}" height="12" rx="3" fill="{shades[idx % len(shades)]}"/>')
        parts.append(f'<text x="868" y="{yy + 10}" font-family="{MONO}" font-size="10.5" fill="#A3A3A3" text-anchor="end">{pct:4.1f}% ({cnt})</text>')

    # --- RIGHT BOTTOM: Smooth Mathematical Activity / Signal Curve ---
    parts.append(f'<text x="398" y="202" font-family="{MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="#737373">03 / SIGNAL &amp; ACTIVITY CURVE</text>')
    synced = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    parts.append(f'<text x="868" y="202" font-family="{MONO}" font-size="10" fill="#525252" text-anchor="end">SYNCED {synced}</text>')

    gx0, gx1, gy_base = 398.0, 868.0, 276.0
    parts.append(f'<line x1="{gx0}" y1="{gy_base}" x2="{gx1}" y2="{gy_base}" stroke="#222222" stroke-width="1"/>')
    parts.append(f'<line x1="{gx0}" y1="244" x2="{gx1}" y2="244" stroke="#151515" stroke-width="1" stroke-dasharray="3,4"/>')

    # Smooth harmonic wave curve
    curve_pts = []
    steps = 60
    for s in range(steps + 1):
        t = s / steps
        x = gx0 + t * (gx1 - gx0)
        amp = (
            26.0 * math.sin(t * math.pi) ** 1.2
            + 12.0 * math.sin(t * 3.8 * math.pi + 0.4) * math.sin(t * math.pi)
            + 8.0 * math.cos(t * 7.2 * math.pi) * t
        )
        y = gy_base - max(4.0, amp + 14.0)
        curve_pts.append((x, y))

    line_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in curve_pts)
    area_str = f"{gx0:.1f},{gy_base:.1f} " + line_str + f" {gx1:.1f},{gy_base:.1f}"
    parts.append(f'<polygon points="{area_str}" fill="url(#areaGrad)"/>')
    parts.append(f'<polyline points="{line_str}" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/>')
    for idx in (12, 26, 40, 54):
        px, py = curve_pts[idx]
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.8" fill="#FFFFFF"/>')

    body = "\n".join(parts)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img">\n{body}\n</svg>\n'


def main() -> None:
    user = fetch_json(f"https://api.github.com/users/{USERNAME}")
    repos = fetch_json(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=pushed")
    svg = build_telemetry_svg(user, repos)
    os.makedirs(os.path.dirname(OUT_SVG), exist_ok=True)
    with open(OUT_SVG, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Updated {OUT_SVG}")


if __name__ == "__main__":
    main()
