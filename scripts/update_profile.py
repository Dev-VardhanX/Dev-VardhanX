"""Regenerates assets/telemetry.svg, patches live stats into assets/hero.svg,
and cache-busts the image URLs in README.md. Needs GITHUB_TOKEN (Actions gives
one automatically; locally use a PAT: `GITHUB_TOKEN=ghp_xxx python scripts/update_profile.py`).
"""
import hashlib
import json
import math
import os
import re
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

USERNAME = "Dev-VardhanX"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
TELEMETRY = os.path.join(ASSETS, "telemetry.svg")
HERO = os.path.join(ASSETS, "hero.svg")
README = os.path.join(ROOT, "README.md")

MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

# Radar axes: a repo scores for an axis if its language matches OR any keyword
# appears in its name / description / topics. Edit freely.
DOMAINS = {
    "Android":  {"langs": {"Kotlin", "Java"}, "keys": {"android", "compose", "jetpack", "firebase", "hilt"}},
    "AI / CV":  {"langs": {"Jupyter Notebook"}, "keys": {"yolo", "yolo11", "ml", "ai", "cv", "vision", "opencv", "pytorch", "model", "detection"}},
    "Backend":  {"langs": {"Go"}, "keys": {"api", "backend", "server", "fastapi", "flask", "node", "express"}},
    "Web / 3D": {"langs": {"JavaScript", "TypeScript", "HTML", "CSS"}, "keys": {"web", "react", "three", "3d", "next", "website"}},
    "Supabase": {"langs": set(), "keys": {"supabase", "postgres", "sql", "database", "firebase"}},
    "DSA":      {"langs": {"C++", "C"}, "keys": {"dsa", "leetcode", "algorithm", "algorithms", "codeforces", "cp", "visualizer"}},
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount } }
      }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        description
        stargazerCount
        primaryLanguage { name }
        repositoryTopics(first: 10) { nodes { topic { name } } }
        languages(first: 6, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
      }
    }
  }
}
"""


def fetch_data() -> dict:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN (PAT locally, automatic inside GitHub Actions).")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": f"{USERNAME}-telemetry"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode())
    if "errors" in payload:
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def collect(user: dict) -> dict:
    repos = user["repositories"]["nodes"]
    cc = user["contributionsCollection"]

    # languages by bytes across all public repos
    lang_bytes = defaultdict(int)
    for r in repos:
        for e in r["languages"]["edges"]:
            lang_bytes[e["node"]["name"]] += e["size"]

    # radar scores
    counts = Counter()
    for r in repos:
        topics = [t["topic"]["name"] for t in r["repositoryTopics"]["nodes"]]
        text = " ".join([r["name"], r["description"] or "", *topics]).lower()
        tokens = set(re.findall(r"[a-z0-9+#]+", text))
        langs = {e["node"]["name"] for e in r["languages"]["edges"]}
        for axis, cfg in DOMAINS.items():
            if langs & cfg["langs"] or tokens & cfg["keys"]:
                counts[axis] += 1
    radar = [(axis, min(0.96, 0.35 + 0.15 * counts[axis])) for axis in DOMAINS]

    weeks = [sum(d["contributionCount"] for d in w["contributionDays"])
             for w in cc["contributionCalendar"]["weeks"]]

    return {
        "repo_count": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "followers": user["followers"]["totalCount"],
        "commits_1y": cc["totalCommitContributions"],
        "contribs_1y": cc["contributionCalendar"]["totalContributions"],
        "lang_bytes": dict(lang_bytes),
        "radar": radar,
        "weeks": weeks,
    }


def build_telemetry(d: dict) -> str:
    w, h = 900, 310
    parts = [
        f'<rect width="{w}" height="{h}" rx="14" fill="#080808" stroke="#262626" stroke-width="1.5"/>',
        '<defs><linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.24"/>'
        '<stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient></defs>',
        '<line x1="365" y1="24" x2="365" y2="286" stroke="#1C1C1C" stroke-width="1.2" stroke-dasharray="4,4"/>',
    ]

    # 01 radar
    cx, cy, max_r = 182.0, 166.0, 92.0
    parts.append(f'<text x="32" y="38" font-family="{MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="#737373">01 / DOMAIN RADAR</text>')
    axes = d["radar"]
    n = len(axes)
    for ring in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(
            f"{cx + max_r * ring * math.cos(-math.pi / 2 + i * 2 * math.pi / n):.1f},"
            f"{cy + max_r * ring * math.sin(-math.pi / 2 + i * 2 * math.pi / n):.1f}" for i in range(n))
        parts.append(f'<polygon points="{pts}" fill="none" stroke="#1E1E1E" stroke-width="1"/>')
    poly, nodes = [], []
    for i, (label, val) in enumerate(axes):
        ang = -math.pi / 2 + i * 2 * math.pi / n
        ex, ey = cx + max_r * math.cos(ang), cy + max_r * math.sin(ang)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#1E1E1E" stroke-width="1"/>')
        lx, ly = cx + (max_r + 22) * math.cos(ang), cy + (max_r + 18) * math.sin(ang) + 4
        anchor = "middle"
        if math.cos(ang) > 0.25:
            anchor, lx = "start", lx - 4
        elif math.cos(ang) < -0.25:
            anchor, lx = "end", lx + 4
        parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-family="{MONO}" font-size="10.5" font-weight="600" fill="#D4D4D4" text-anchor="{anchor}">{label}</text>')
        vx, vy = cx + max_r * val * math.cos(ang), cy + max_r * val * math.sin(ang)
        poly.append(f"{vx:.1f},{vy:.1f}")
        nodes.append((vx, vy))
    parts.append(f'<polygon points="{" ".join(poly)}" fill="#FFFFFF" fill-opacity="0.10" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/>')
    for vx, vy in nodes:
        parts.append(f'<circle cx="{vx:.1f}" cy="{vy:.1f}" r="3.4" fill="#FFFFFF" stroke="#080808" stroke-width="1.2"/>')

    # 02 languages (by bytes)
    parts.append(f'<text x="398" y="38" font-family="{MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="#737373">02 / LIVE LANGUAGE DISTRIBUTION</text>')
    parts.append(f'<text x="868" y="38" font-family="{MONO}" font-size="10.5" fill="#737373" text-anchor="end">{d["repo_count"]} REPOS · {d["stars"]} STARS</text>')
    total = sum(d["lang_bytes"].values()) or 1
    ranked = sorted(d["lang_bytes"].items(), key=lambda kv: -kv[1])
    langs = ranked[:4]
    rest = sum(v for _, v in ranked[4:])
    if rest:
        langs.append(("Other", rest))
    shades = ["#FFFFFF", "#CCCCCC", "#999999", "#6E6E6E", "#4A4A4A"]
    bar_x, bar_w, y0 = 492, 290, 60
    for idx, (name, b) in enumerate(langs):
        pct = b / total * 100
        yy = y0 + idx * 24
        parts.append(f'<text x="398" y="{yy + 10}" font-family="{MONO}" font-size="11" font-weight="600" fill="#E5E5E5">{name}</text>')
        parts.append(f'<rect x="{bar_x}" y="{yy}" width="{bar_w}" height="12" rx="3" fill="#141414"/>')
        parts.append(f'<rect x="{bar_x}" y="{yy}" width="{max(8.0, pct / 100 * bar_w):.1f}" height="12" rx="3" fill="{shades[idx]}"/>')
        parts.append(f'<text x="868" y="{yy + 10}" font-family="{MONO}" font-size="10.5" fill="#A3A3A3" text-anchor="end">{pct:4.1f}%</text>')

    # 03 real contribution curve (52 weeks, lightly smoothed)
    parts.append(f'<text x="398" y="202" font-family="{MONO}" font-size="11" font-weight="600" letter-spacing="1.8" fill="#737373">03 / ACTIVITY · {d["contribs_1y"]} CONTRIBUTIONS (1Y)</text>')
    parts.append(f'<text x="868" y="202" font-family="{MONO}" font-size="10" fill="#525252" text-anchor="end">SYNCED {datetime.now(timezone.utc):%Y-%m-%d}</text>')
    gx0, gx1, base = 398.0, 868.0, 276.0
    parts.append(f'<line x1="{gx0}" y1="{base}" x2="{gx1}" y2="{base}" stroke="#222222" stroke-width="1"/>')
    wk = d["weeks"] or [0]
    sm = [sum(wk[max(0, i - 1): i + 2]) / len(wk[max(0, i - 1): i + 2]) for i in range(len(wk))]
    mx = max(sm) or 1
    step = (gx1 - gx0) / max(1, len(sm) - 1)
    pts = [(gx0 + i * step, base - 6 - (v / mx) * 50) for i, v in enumerate(sm)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    parts.append(f'<polygon points="{gx0},{base} {line} {gx1},{base}" fill="url(#areaGrad)"/>')
    parts.append(f'<polyline points="{line}" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/>')
    peak = max(range(len(pts)), key=lambda i: sm[i])
    for i in {peak, len(pts) - 1}:
        parts.append(f'<circle cx="{pts[i][0]:.1f}" cy="{pts[i][1]:.1f}" r="3" fill="#FFFFFF"/>')

    body = "\n".join(parts)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" role="img">\n{body}\n</svg>\n'


def patch_hero(d: dict) -> str:
    """Rewrites the three stat pills in hero.svg (matched by x position)."""
    svg = open(HERO, encoding="utf-8", newline="").read()
    stats = {
        "101.0": f'{d["repo_count"]} PUBLIC REPOS',
        "239.0": f'{d["commits_1y"]} COMMITS (1Y)',
        "382.0": f'{d["stars"]} STARS · {d["followers"]} FOLLOWERS',
    }
    for x, text in stats.items():
        svg = re.sub(rf'(<text x="{re.escape(x)}"[^>]*>)[^<]*(</text>)', rf"\g<1>{text}\g<2>", svg, count=1)
    return svg


def main() -> None:
    d = collect(fetch_data())
    os.makedirs(ASSETS, exist_ok=True)
    tel, hero = build_telemetry(d), patch_hero(d)
    open(TELEMETRY, "w", encoding="utf-8").write(tel)
    open(HERO, "w", encoding="utf-8", newline="").write(hero)

    # cache-bust: ?v=<hash of content> only changes when the visuals change
    # (ignore the SYNCED date so it doesn't force a commit every day)
    stable = re.sub(r"SYNCED \d{4}-\d{2}-\d{2}", "", tel) + hero
    ver = hashlib.sha1(stable.encode()).hexdigest()[:8]
    rd = open(README, encoding="utf-8").read()
    rd = re.sub(r"(\./assets/(?:hero|telemetry)\.svg)(?:\?v=\w+)?", rf"\1?v={ver}", rd)
    open(README, "w", encoding="utf-8").write(rd)
    print(f"Updated telemetry + hero (v={ver})")


if __name__ == "__main__":
    main()
