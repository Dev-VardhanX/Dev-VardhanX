"""Regenerates assets/specimen-dark.svg and assets/specimen-light.svg from live
GitHub profile data and updates the cache-busting query hashes in README.md.

Uses the GitHub GraphQL API when GITHUB_TOKEN is set (automatic in Actions),
with a public REST + calendar fallback for local runs without a token.
"""
import hashlib
import json
import math
import os
import re
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

USERNAME = "Dev-VardhanX"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
SPECIMEN_DARK = os.path.join(ASSETS, "specimen-dark.svg")
SPECIMEN_LIGHT = os.path.join(ASSETS, "specimen-light.svg")
README = os.path.join(ROOT, "README.md")

SANS = "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', monospace"

# Bahnschrift Bold (wght=700, wdth=100) vector outline for "DEV VARDHAN" (UPEM=2048)
TITLE_PATH = (
    "M298 0V264H647Q782 264 856 330Q930 395 930 513V941Q930 1060 856 1125Q782 1190 647 1190H298"
    "V1454H641Q915 1454 1064 1318Q1214 1181 1214 933V521Q1214 366 1150 248Q1086 131 958 66Q831 0 640 0Z"
    "M160 0V1454H434V0Z M1584 0V1454H1858V0ZM1683 0V264H2558V0ZM1683 590V854H2448V590ZM1683 1190V1454H2558V1190Z "
    "M3222 0 2738 1454H3020L3329 484L3638 1454H3920L3436 0Z M5134 0 4650 1454H4932L5241 484L5550 1454H5832L5348 0Z "
    "M5942 0 6498 1454H6672L7228 0H6933L6585 993L6237 0ZM6209 233V497H6974V233Z "
    "M7597 585V849H8103Q8167 849 8206 896Q8244 943 8245 1020Q8245 1097 8206 1144Q8168 1191 8103 1191H7597"
    "V1455H8125Q8246 1455 8336 1401Q8427 1347 8477 1249Q8527 1151 8527 1020Q8527 889 8476 791Q8426 693 8336 639"
    "Q8246 585 8125 585ZM7488 0V1455H7762V0ZM8256 0 7903 630 8196 676 8588 0Z "
    "M9041 0V264H9390Q9525 264 9599 330Q9673 395 9673 513V941Q9673 1060 9599 1125Q9525 1190 9390 1190H9041"
    "V1454H9384Q9658 1454 9808 1318Q9957 1181 9957 933V521Q9957 366 9893 248Q9829 131 9702 66Q9574 0 9383 0Z"
    "M8903 0V1454H9177V0Z M11123 0V1454H11397V0ZM10327 0V1454H10601V0ZM10454 589V853H11301V589Z "
    "M11657 0 12213 1454H12387L12943 0H12648L12300 993L11952 0ZM11924 233V497H12689V233Z "
    "M13203 1V1454H13538L14079 340L14055 314V1454H14317V1H13980L13441 1098L13465 1124V1Z"
)

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 6, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""

THEMES = {
    "dark": {
        "ink": "#F4F4F5",
        "ink2": "#D4D4D8",
        "muted": "#9CA3AF",
        "dim": "#71717A",
        "rule": "#27272A",
        "track": "#1E1E22",
        "shades": ["#F4F4F5", "#B4B4BE", "#7A7A86", "#52525B", "#323238"],
    },
    "light": {
        "ink": "#09090B",
        "ink2": "#27272A",
        "muted": "#52525B",
        "dim": "#71717A",
        "rule": "#E4E4E7",
        "track": "#F1F1F4",
        "shades": ["#09090B", "#3F3F46", "#71717A", "#A1A1AA", "#D4D4D8"],
    },
}


def fetch_graphql(token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": f"{USERNAME}-specimen"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode())
    if "errors" in payload:
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    user = payload["data"]["user"]
    repos = user["repositories"]["nodes"]
    cc = user["contributionsCollection"]

    lang_bytes = defaultdict(int)
    for r in repos:
        for e in r["languages"]["edges"]:
            lang_bytes[e["node"]["name"]] += e["size"]

    days = [
        (d["date"], d["contributionCount"])
        for w in cc["contributionCalendar"]["weeks"]
        for d in w["contributionDays"]
    ]
    weeks = [sum(d["contributionCount"] for d in w["contributionDays"])
             for w in cc["contributionCalendar"]["weeks"]]

    return {
        "repo_count": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "followers": user["followers"]["totalCount"],
        "commits_1y": cc["totalCommitContributions"],
        "contribs_1y": cc["contributionCalendar"]["totalContributions"],
        "lang_bytes": dict(lang_bytes),
        "days": days,
        "weeks": weeks,
    }


def fetch_public_fallback() -> dict:
    def get_json(url: str):
        req = urllib.request.Request(url, headers={"User-Agent": f"{USERNAME}-specimen"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode())

    user = get_json(f"https://api.github.com/users/{USERNAME}")
    repos = [r for r in get_json(f"https://api.github.com/users/{USERNAME}/repos?per_page=100")
             if not r.get("fork")]

    lang_bytes = defaultdict(int)
    for r in repos:
        for lname, sz in get_json(r["languages_url"]).items():
            lang_bytes[lname] += sz

    req_html = urllib.request.Request(
        f"https://github.com/users/{USERNAME}/contributions",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    html = urllib.request.urlopen(req_html, timeout=20).read().decode("utf-8")
    m_tot = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
    contribs_1y = int(m_tot.group(1).replace(",", "")) if m_tot else 0

    cells = {}
    pat = r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[\d-]+)"|id="(contribution-day-component-[\d-]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"'
    for m in re.finditer(pat, html):
        if m.group(1):
            cells[m.group(2)] = m.group(1)
        else:
            cells[m.group(3)] = m.group(4)

    day_map = {}
    for cid, txt in re.findall(r'for="(contribution-day-component-[\d-]+)"[^>]*>([^<]+)<', html):
        if cid in cells:
            num = 0 if txt.startswith("No ") else int(re.search(r"(\d+)", txt).group(1))
            day_map[cells[cid]] = num

    days = sorted(day_map.items())
    # Group chronological days into 7-day weeks
    weeks = [sum(c for _, c in days[i:i + 7]) for i in range(0, len(days), 7)]

    return {
        "repo_count": user["public_repos"],
        "stars": sum(r["stargazers_count"] for r in repos),
        "followers": user["followers"],
        "commits_1y": contribs_1y,
        "contribs_1y": contribs_1y,
        "lang_bytes": dict(lang_bytes),
        "days": days,
        "weeks": weeks[-52:],
    }


def compute_metrics(raw: dict) -> dict:
    days = raw["days"][-365:] if len(raw["days"]) >= 365 else raw["days"]
    weeks = raw["weeks"][-52:]

    cur_streak, best_streak, run = 0, 0, 0
    for _, c in raw["days"]:
        if c > 0:
            run += 1
            best_streak = max(best_streak, run)
        else:
            run = 0
    for idx, (_, c) in enumerate(reversed(raw["days"])):
        if c > 0:
            cur_streak += 1
        elif idx == 0:
            continue
        else:
            break

    total_bytes = sum(raw["lang_bytes"].values()) or 1
    entropy = 0.0
    for b in raw["lang_bytes"].values():
        if b > 0:
            p = b / total_bytes
            entropy -= p * math.log2(p)

    ranked = sorted(raw["lang_bytes"].items(), key=lambda kv: -kv[1])
    langs = ranked[:4]
    rest = sum(v for _, v in ranked[4:])
    if rest:
        langs.append(("Other", rest))

    active_days = sum(1 for _, c in days if c > 0)
    max_day = max((c for _, c in days), default=0)
    mean_day = (sum(c for _, c in days) / len(days)) if days else 0.0

    return {
        **raw,
        "days_365": days,
        "weeks_52": weeks,
        "cur_streak": cur_streak,
        "best_streak": best_streak,
        "entropy": entropy,
        "total_bytes": total_bytes,
        "top_langs": langs,
        "active_days": active_days,
        "max_day": max_day,
        "mean_day": mean_day,
    }


def gaussian_smooth_linear(vals: list[int], samples: int = 156, sigma: float = 1.4) -> list[tuple[float, float]]:
    n = len(vals)
    if n <= 1:
        return [(0.0, float(vals[0] if vals else 0))]
    out = []
    denom_two_sig2 = 2.0 * sigma * sigma
    for s in range(samples):
        u = (s / (samples - 1)) * (n - 1)
        num, den = 0.0, 0.0
        for k, v in enumerate(vals):
            w = math.exp(-((u - k) ** 2) / denom_two_sig2)
            num += v * w
            den += w
        out.append((u / (n - 1), num / den))
    return out


def gaussian_smooth_circular(vals: list[float], sigma: float = 6.5) -> list[float]:
    n = len(vals)
    if n == 0:
        return []
    out = []
    denom_two_sig2 = 2.0 * sigma * sigma
    for i in range(n):
        num, den = 0.0, 0.0
        for j, v in enumerate(vals):
            dist = min(abs(i - j), n - abs(i - j))
            w = math.exp(-(dist * dist) / denom_two_sig2)
            num += v * w
            den += w
        out.append(num / den)
    return out


def build_specimen(d: dict, mode: str) -> str:
    t = THEMES[mode]
    W, H = 960, 506
    grad_id = f"terrainGrad_{mode}"

    parts = [
        f'<defs>',
        f'  <linearGradient id="{grad_id}" x1="0" y1="0" x2="0" y2="1">',
        f'    <stop offset="0%" stop-color="{t["ink"]}" stop-opacity="0.18"/>',
        f'    <stop offset="100%" stop-color="{t["ink"]}" stop-opacity="0.0"/>',
        f'  </linearGradient>',
        f'</defs>',
    ]

    # Precision corner registration ticks (optical viewfinder crosshairs, no clunky card box)
    m = 10
    for (cx, cy, dx, dy) in [(0, 0, m, m), (W, 0, -m, m), (0, H, m, -m), (W, H, -m, -m)]:
        parts.append(
            f'<path d="M {cx + dx} {cy + 0.5 if cy == 0 else cy - 0.5} H {cx + (0.5 if cx == 0 else -0.5)} '
            f'V {cy + dy}" fill="none" stroke="{t["dim"]}" stroke-width="1" stroke-opacity="0.5"/>'
        )

    # =========================================================================
    # HEADER BAND (y = 14 .. 118)
    # =========================================================================
    parts.append(f'<text x="16" y="24" font-family="{MONO}" font-size="10" font-weight="600" letter-spacing="1.6" fill="{t["muted"]}">SPECIMEN // DEV-VARDHANX</text>')
    parts.append(f'<text x="944" y="24" font-family="{MONO}" font-size="10" letter-spacing="1.4" fill="{t["muted"]}" text-anchor="end">B.TECH CSE (AI &amp; ML) · RKGIT · GHAZIABAD</text>')

    # Bahnschrift Bold vector path title ("DEV VARDHAN")
    scale = 48.0 / 2048.0
    parts.append(f'<g transform="translate(15, 76) scale({scale:.5f}, {-scale:.5f})"><path d="{TITLE_PATH}" fill="{t["ink"]}"/></g>')

    # Pulsing status beacon + focus subtitle
    parts.append(f'<circle cx="20" cy="96" r="3" fill="{t["ink"]}"/>')
    parts.append(
        f'<circle cx="20" cy="96" r="3" fill="none" stroke="{t["ink"]}" stroke-width="1">'
        f'<animate attributeName="r" values="3;9" dur="2.6s" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values="0.7;0" dur="2.6s" repeatCount="indefinite"/>'
        f'</circle>'
    )
    parts.append(f'<text x="34" y="100" font-family="{MONO}" font-size="10.5" letter-spacing="1.1" fill="{t["ink2"]}">ANDROID (KOTLIN)  /  COMPUTER VISION (YOLO11)  /  FULL-STACK</text>')

    # Header hairline
    parts.append(f'<line x1="16" y1="118" x2="944" y2="118" stroke="{t["rule"]}" stroke-width="1"/>')

    # Vertical column separator
    parts.append(f'<line x1="484" y1="132" x2="484" y2="492" stroke="{t["rule"]}" stroke-width="1"/>')

    # =========================================================================
    # LEFT COLUMN (x = 16 .. 464)
    # =========================================================================
    # A) 4-cell Metric Ledger (y = 136 .. 188)
    metrics = [
        (16, 108, "REPOS", str(d["repo_count"])),
        (124, 114, "COMMITS · 1Y", str(d["commits_1y"])),
        (244, 122, "STREAK / MAX", f'{d["cur_streak"]}d / {d["best_streak"]}d'),
        (372, 92, "STARS / FLW", f'{d["stars"]} / {d["followers"]}'),
    ]
    for idx, (mx, mw, lbl, val) in enumerate(metrics):
        parts.append(f'<text x="{mx}" y="144" font-family="{MONO}" font-size="9" letter-spacing="1.2" fill="{t["muted"]}">{lbl}</text>')
        parts.append(f'<text x="{mx}" y="174" font-family="{SANS}" font-size="21" font-weight="700" fill="{t["ink"]}">{val}</text>')
        if idx < len(metrics) - 1:
            vx = mx + mw + 6
            parts.append(f'<line x1="{vx}" y1="134" x2="{vx}" y2="180" stroke="{t["rule"]}" stroke-width="1"/>')

    parts.append(f'<line x1="16" y1="194" x2="464" y2="194" stroke="{t["rule"]}" stroke-width="1"/>')

    # B) 01 // 52-WEEK COMMIT TERRAIN (y = 214 .. 364)
    wk = d["weeks_52"] or [0]
    w_peak = max(wk)
    w_peak_idx = wk.index(w_peak)
    parts.append(f'<text x="16" y="216" font-family="{MONO}" font-size="10" font-weight="600" letter-spacing="1.4" fill="{t["muted"]}">01 // 52-WEEK COMMIT TERRAIN</text>')
    parts.append(f'<text x="464" y="216" font-family="{MONO}" font-size="9.5" fill="{t["muted"]}" text-anchor="end">PEAK {w_peak}/WK · {d["contribs_1y"]} TOTAL</text>')

    tx0, tx1 = 18.0, 462.0
    ty_top, ty_base = 236.0, 336.0
    th = ty_base - ty_top
    w_max = max(wk) or 1

    # Horizontal grid rules
    for frac in (0.0, 0.33, 0.66, 1.0):
        gy = ty_base - frac * th
        dash = ' stroke-dasharray="2,4"' if frac > 0 else ""
        parts.append(f'<line x1="{tx0}" y1="{gy:.1f}" x2="{tx1}" y2="{gy:.1f}" stroke="{t["rule"]}" stroke-width="1"{dash}/>')

    # 52 discrete impulse stems (highlight peak stem cleanly)
    n_wk = len(wk)
    for k, val in enumerate(wk):
        sx = tx0 + (k / max(1, n_wk - 1)) * (tx1 - tx0)
        sy = ty_base - (val / w_max) * th
        is_pk = (k == w_peak_idx)
        st_op = "0.78" if is_pk else "0.28"
        st_w = "1.6" if is_pk else "1.25"
        dash_pk = ' stroke-dasharray="2,2"' if is_pk else ""
        parts.append(f'<line x1="{sx:.1f}" y1="{ty_base:.1f}" x2="{sx:.1f}" y2="{sy:.1f}" stroke="{t["ink"]}" stroke-opacity="{st_op}" stroke-width="{st_w}" stroke-linecap="round"{dash_pk}/>')

    # Smooth Gaussian kernel density curve
    smooth_pts = gaussian_smooth_linear(wk, samples=156, sigma=1.4)
    s_max = max((v for _, v in smooth_pts), default=1.0) or 1.0
    scale_ref = max(w_max, s_max)
    curve_xy = [(tx0 + u * (tx1 - tx0), ty_base - (v / scale_ref) * th) for u, v in smooth_pts]
    poly_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in curve_xy)
    parts.append(f'<polygon points="{tx0:.1f},{ty_base:.1f} {poly_str} {tx1:.1f},{ty_base:.1f}" fill="url(#{grad_id})"/>')
    parts.append(f'<polyline points="{poly_str}" fill="none" stroke="{t["ink"]}" stroke-width="1.75" stroke-linejoin="round"/>')

    # Peak week reticle & safe-aligned annotation
    pk_x = tx0 + (w_peak_idx / max(1, n_wk - 1)) * (tx1 - tx0)
    pk_y = ty_base - (w_peak / scale_ref) * th
    parts.append(f'<circle cx="{pk_x:.1f}" cy="{pk_y:.1f}" r="3" fill="{t["ink"]}"/>')
    parts.append(f'<circle cx="{pk_x:.1f}" cy="{pk_y:.1f}" r="6" fill="none" stroke="{t["ink"]}" stroke-opacity="0.4" stroke-width="1"/>')
    pk_anchor = "end" if w_peak_idx > n_wk * 0.72 else ("start" if w_peak_idx < n_wk * 0.25 else "middle")
    pk_lx = pk_x - 8 if pk_anchor == "end" else (pk_x + 8 if pk_anchor == "start" else pk_x)
    parts.append(f'<text x="{pk_lx:.1f}" y="{max(ty_top + 6, pk_y - 8):.1f}" font-family="{MONO}" font-size="8.5" font-weight="600" fill="{t["ink2"]}" text-anchor="{pk_anchor}">PK {w_peak}</text>')

    # Time axis ticks
    for frac, lbl in [(0.0, "-52W"), (0.25, "-39W"), (0.5, "-26W"), (0.75, "-13W"), (1.0, "NOW")]:
        ax_x = tx0 + frac * (tx1 - tx0)
        anc = "start" if frac == 0.0 else ("end" if frac == 1.0 else "middle")
        parts.append(f'<text x="{ax_x:.1f}" y="352" font-family="{MONO}" font-size="8.5" fill="{t["dim"]}" text-anchor="{anc}">{lbl}</text>')

    parts.append(f'<line x1="16" y1="368" x2="464" y2="368" stroke="{t["rule"]}" stroke-width="1"/>')

    # C) 02 // CODEBASE SPECTRUM & SHANNON ENTROPY (y = 388 .. 492)
    parts.append(f'<text x="16" y="390" font-family="{MONO}" font-size="10" font-weight="600" letter-spacing="1.4" fill="{t["muted"]}">02 // CODEBASE SPECTRUM</text>')
    parts.append(f'<text x="464" y="390" font-family="{MONO}" font-size="9.5" fill="{t["muted"]}" text-anchor="end">H = {d["entropy"]:.2f} BITS</text>')

    bar_x, bar_w, bar_y, bar_h = 16.0, 448.0, 404.0, 9.0
    gap = 2.0
    langs = d["top_langs"]
    usable_w = bar_w - gap * max(0, len(langs) - 1)
    cur_x = bar_x
    for idx, (lname, b) in enumerate(langs):
        seg_w = max(4.0, (b / d["total_bytes"]) * usable_w)
        parts.append(f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" rx="1.5" fill="{t["shades"][idx % 5]}"/>')
        cur_x += seg_w + gap

    # Clean 2-column legend BELOW bar (impossible to collide with bar or percentage)
    for idx, (lname, b) in enumerate(langs):
        pct = (b / d["total_bytes"]) * 100.0
        col_i = idx % 2
        row_i = idx // 2
        lx = 16.0 if col_i == 0 else 252.0
        rx = 228.0 if col_i == 0 else 464.0
        ly = 438.0 + row_i * 22.0
        parts.append(f'<rect x="{lx}" y="{ly - 7.5}" width="7.5" height="7.5" rx="1.2" fill="{t["shades"][idx % 5]}"/>')
        parts.append(f'<text x="{lx + 14}" y="{ly}" font-family="{MONO}" font-size="10" font-weight="600" fill="{t["ink2"]}">{lname}</text>')
        parts.append(f'<text x="{rx}" y="{ly}" font-family="{MONO}" font-size="10" fill="{t["muted"]}" text-anchor="end">{pct:4.1f}%</text>')

    # =========================================================================
    # RIGHT COLUMN (x = 504 .. 944): 03 // 365-DAY POLAR CHRONOGRAPH
    # =========================================================================
    parts.append(f'<text x="504" y="144" font-family="{MONO}" font-size="10" font-weight="600" letter-spacing="1.4" fill="{t["muted"]}">03 // 365-DAY POLAR CHRONOGRAPH</text>')
    parts.append(f'<text x="944" y="144" font-family="{MONO}" font-size="9.5" fill="{t["muted"]}" text-anchor="end">{d["active_days"]}/{len(d["days_365"])} ACTIVE DAYS</text>')

    cx, cy = 724.0, 314.0
    r_inner_core = 44.0
    r_smooth_min, r_smooth_max = 48.0, 80.0
    r_day_base, r_day_max = 86.0, 134.0
    r_dial = 140.0
    r_month = 154.0

    # Concentric calibration circles
    for rr, op in [(r_inner_core, 0.25), (r_day_base, 0.22), (r_dial, 0.22)]:
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{rr}" fill="none" stroke="{t["dim"]}" stroke-opacity="{op}" stroke-width="0.8"/>')

    # Cardinal crosshairs
    for deg in (0, 90, 180, 270):
        ang = math.radians(deg - 90)
        x1, y1 = cx + r_inner_core * math.cos(ang), cy + r_inner_core * math.sin(ang)
        x2, y2 = cx + r_dial * math.cos(ang), cy + r_dial * math.sin(ang)
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t["rule"]}" stroke-width="0.8" stroke-dasharray="2,3"/>')

    # 72 calibration ticks inward (5-deg minor, 30-deg major)
    for step in range(72):
        ang = -math.pi / 2 + step * (2 * math.pi / 72)
        is_maj = step % 6 == 0
        t_len = 4.5 if is_maj else 2.0
        t_op = 0.45 if is_maj else 0.20
        x1, y1 = cx + (r_dial - t_len) * math.cos(ang), cy + (r_dial - t_len) * math.sin(ang)
        x2, y2 = cx + r_dial * math.cos(ang), cy + r_dial * math.sin(ang)
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t["ink"]}" stroke-opacity="{t_op}" stroke-width="0.8"/>')

    # 365 daily radial commit spikes + non-overlapping month labels
    days_365 = d["days_365"]
    n_days = max(1, len(days_365))
    log_max = math.log1p(d["max_day"] or 1)
    month_abbr = ["", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    month_indices = defaultdict(list)

    for i, (dt_str, cnt) in enumerate(days_365):
        ang = -math.pi / 2 + (i / n_days) * 2 * math.pi
        cos_a, sin_a = math.cos(ang), math.sin(ang)

        if len(dt_str) == 10:
            month_indices[dt_str[:7]].append((i, int(dt_str[8:10])))

        if cnt == 0:
            x1, y1 = cx + r_day_base * cos_a, cy + r_day_base * sin_a
            x2, y2 = cx + (r_day_base + 2.5) * cos_a, cy + (r_day_base + 2.5) * sin_a
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t["dim"]}" stroke-opacity="0.32" stroke-width="0.9"/>')
        else:
            norm = math.log1p(cnt) / log_max
            r_out = r_day_base + 5.0 + norm * (r_day_max - r_day_base - 5.0)
            op = 0.44 + 0.56 * norm
            x1, y1 = cx + r_day_base * cos_a, cy + r_day_base * sin_a
            x2, y2 = cx + r_out * cos_a, cy + r_out * sin_a
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t["ink"]}" stroke-opacity="{op:.2f}" stroke-width="1.35" stroke-linecap="round"/>')
            if cnt == d["max_day"]:
                tx, ty = cx + (r_out + 4.5) * cos_a, cy + (r_out + 4.5) * sin_a
                parts.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="2.2" fill="{t["ink"]}"/>')

    # Render month boundary ticks (1st of month outward) & exactly one label per calendar month
    for ym, items in month_indices.items():
        for idx_day, day_num in items:
            if day_num == 1:
                ang_b = -math.pi / 2 + (idx_day / n_days) * 2 * math.pi
                bx1, by1 = cx + r_dial * math.cos(ang_b), cy + r_dial * math.sin(ang_b)
                bx2, by2 = cx + (r_dial + 6.5) * math.cos(ang_b), cy + (r_dial + 6.5) * math.sin(ang_b)
                parts.append(f'<line x1="{bx1:.1f}" y1="{by1:.1f}" x2="{bx2:.1f}" y2="{by2:.1f}" stroke="{t["ink"]}" stroke-opacity="0.65" stroke-width="1"/>')

    seen_m_idx = set()
    for ym, items in sorted(month_indices.items(), key=lambda kv: -len(kv[1])):
        m_idx = int(ym[5:7])
        if m_idx in seen_m_idx or len(items) < 10:
            continue
        seen_m_idx.add(m_idx)
        mid_i = items[len(items) // 2][0]
        ang_m = -math.pi / 2 + (mid_i / n_days) * 2 * math.pi
        # Offset slightly away from exact 12 o'clock NOW triangle if within 7 deg
        if abs(math.sin(ang_m)) > 0.99 and math.cos(ang_m) > -0.15:
            ang_m -= 0.08
        mx = cx + r_month * math.cos(ang_m)
        my = cy + r_month * math.sin(ang_m) + 3
        parts.append(f'<text x="{mx:.1f}" y="{my:.1f}" font-family="{MONO}" font-size="8" font-weight="600" fill="{t["muted"]}" text-anchor="middle">{month_abbr[m_idx]}</text>')

    # Subtle 12 o'clock NOW marker triangle on outer dial
    parts.append(f'<polygon points="{cx},{cy - r_dial - 1} {cx - 2.8},{cy - r_dial - 6} {cx + 2.8},{cy - r_dial - 6}" fill="{t["ink"]}" fill-opacity="0.85"/>')

    # Periodic circular Gaussian momentum envelope inside the daily ring
    log_vals = [math.log1p(c) for _, c in days_365]
    circ_smooth = gaussian_smooth_circular(log_vals, sigma=6.5)
    cs_max = max(circ_smooth) or 1.0
    env_pts = []
    for i, sv in enumerate(circ_smooth):
        ang = -math.pi / 2 + (i / n_days) * 2 * math.pi
        rr = r_smooth_min + (sv / cs_max) * (r_smooth_max - r_smooth_min)
        env_pts.append(f"{cx + rr * math.cos(ang):.1f},{cy + rr * math.sin(ang):.1f}")
    if env_pts:
        parts.append(f'<polygon points="{" ".join(env_pts)}" fill="{t["ink"]}" fill-opacity="0.09" stroke="{t["ink"]}" stroke-width="1.45" stroke-linejoin="round"/>')

    # Subtle rotating precision chronometer sweep needle (pure SVG SMIL)
    parts.append(
        f'<g>'
        f'<line x1="{cx}" y1="{cy - r_inner_core}" x2="{cx}" y2="{cy - r_dial}" stroke="{t["ink"]}" stroke-opacity="0.32" stroke-width="0.9"/>'
        f'<circle cx="{cx}" cy="{cy - r_dial}" r="2.5" fill="none" stroke="{t["ink"]}" stroke-opacity="0.55" stroke-width="1"/>'
        f'<animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="60s" repeatCount="indefinite"/>'
        f'</g>'
    )

    # Center core telemetry readout
    parts.append(f'<text x="{cx}" y="{cy - 2}" font-family="{SANS}" font-size="22" font-weight="700" fill="{t["ink"]}" text-anchor="middle">{d["contribs_1y"]}</text>')
    parts.append(f'<text x="{cx}" y="{cy + 12}" font-family="{MONO}" font-size="7.5" letter-spacing="1.2" fill="{t["muted"]}" text-anchor="middle">SIGNALS · 1Y</text>')
    parts.append(f'<text x="{cx}" y="{cy + 25}" font-family="{MONO}" font-size="8" fill="{t["dim"]}" text-anchor="middle">PEAK {d["max_day"]}/D</text>')

    # Bottom right telemetry footer
    synced = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    parts.append(f'<text x="504" y="490" font-family="{MONO}" font-size="9" fill="{t["dim"]}">MEAN {d["mean_day"]:.2f}/DAY · MAX {d["max_day"]}/DAY</text>')
    parts.append(f'<text x="944" y="490" font-family="{MONO}" font-size="9" fill="{t["dim"]}" text-anchor="end">SYNCED {synced}</text>')

    body = "\n".join(parts)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img">\n{body}\n</svg>\n'


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN")
    raw = fetch_graphql(token) if token else fetch_public_fallback()
    data = compute_metrics(raw)

    os.makedirs(ASSETS, exist_ok=True)
    dark_svg = build_specimen(data, "dark")
    light_svg = build_specimen(data, "light")

    with open(SPECIMEN_DARK, "w", encoding="utf-8") as f:
        f.write(dark_svg)
    with open(SPECIMEN_LIGHT, "w", encoding="utf-8") as f:
        f.write(light_svg)

    stable = re.sub(r"SYNCED \d{4}-\d{2}-\d{2}", "", dark_svg)
    ver = hashlib.sha1(stable.encode()).hexdigest()[:8]

    with open(README, "r", encoding="utf-8") as f:
        rd = f.read()
    rd_new = re.sub(
        r"(\./assets/specimen-(?:dark|light)\.svg)(?:\?v=\w+)?",
        rf"\1?v={ver}",
        rd,
    )
    if rd_new != rd:
        with open(README, "w", encoding="utf-8") as f:
            f.write(rd_new)
    print(f"Updated specimen-dark.svg & specimen-light.svg (v={ver})")


if __name__ == "__main__":
    main()
