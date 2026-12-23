#!/usr/bin/env python3
"""
Generates assets/stats.svg and assets/languages.svg from LIVE GitHub data.

* No third-party widget servers: it only talks to github.com / api.github.com.
* Standard library only (no pip install needed).
* If any data source fails, the previous SVGs are left untouched.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "VedantPanchal23")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSETS = os.path.join(ROOT, "assets")
SANS = "'Inter','Segoe UI',-apple-system,BlinkMacSystemFont,'Helvetica Neue',Arial,sans-serif"
LANG_COLORS = {
    "Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Java": "#b07219",
    "C++": "#f34b7d", "C": "#8a8a8a", "Dart": "#00B4AB", "HTML": "#e34c26", "CSS": "#8957e5",
    "Shell": "#89e051", "Dockerfile": "#384d54", "PLpgSQL": "#336790", "Other": "#6e7681",
}
EXCLUDED_LANGS = {"Jupyter Notebook"}  # notebooks inflate byte counts, so they are not counted


def http_get(url, accept=None):
    headers = {"User-Agent": "profile-readme-stats"}
    if accept:
        headers["Accept"] = accept
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def get_repos():
    local = os.environ.get("REPOS_JSON")  # optional offline/testing override
    if local:
        return [r for r in json.load(open(local)) if not r.get("fork")]
    repos, page = [], 1
    while True:
        batch = json.loads(http_get(
            f"https://api.github.com/users/{USER}/repos?per_page=100&page={page}&type=owner",
            "application/vnd.github+json"))
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    return [r for r in repos if not r.get("fork")]


def get_language_bytes(repos):
    total = Counter()
    try:
        for r in repos:
            data = json.loads(http_get(f"https://api.github.com/repos/{USER}/{r['name']}/languages",
                                       "application/vnd.github+json"))
            for lang, n in data.items():
                if lang not in EXCLUDED_LANGS:
                    total[lang] += n
    except Exception as exc:  # rate limit etc.
        print("language bytes unavailable:", exc)
        return None
    return total or None


def get_contribution_days(years):
    days = {}
    for y in years:
        html = http_get(f"https://github.com/users/{USER}/contributions?from={y}-01-01&to={y}-12-31")
        cells = re.findall(r'<td[^>]*data-date="([0-9-]+)"[^>]*?id="([^"]+)"', html)
        tips = dict(re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)</tool-tip>', html))
        if not cells:
            raise RuntimeError(f"no contribution cells parsed for {y}")
        for d, cid in cells:
            m = re.match(r"(\d[\d,]*) contribution", tips.get(cid, "").strip())
            days[d] = int(m.group(1).replace(",", "")) if m else 0
    return days


def compute(days, today):
    ds = sorted(d for d in days if d <= today.isoformat())
    total = sum(days[d] for d in ds)
    year_ago = (today - dt.timedelta(days=364)).isoformat()
    last_year = sum(days[d] for d in ds if d >= year_ago)
    longest, cur, start, prev, best = 0, 0, None, None, (0, None, None)
    for d in ds:
        dd = dt.date.fromisoformat(d)
        if days[d] > 0:
            if prev and (dd - prev).days == 1:
                cur += 1
            else:
                cur, start = 1, dd
            if cur > best[0]:
                best = (cur, start, dd)
            prev = dd
    first = next((d for d in ds if days[d] > 0), None)
    return {"total": total, "last_year": last_year, "streak": best, "first": first}


def fmt_day(d):
    return f"{d.strftime('%b')} {d.day}"


def stats_svg(stats, n_repos, n_langs, today):
    W, H = 900, 158
    cols = [
        (f"{stats['last_year']:,}", "Contributions", "in the last 12 months"),
        (f"{stats['total']:,}", "Total contributions",
         "since " + (dt.date.fromisoformat(stats["first"]).strftime("%b %Y") if stats["first"] else "joining")),
        (str(n_repos), "Public repositories", f"across {n_langs} languages"),
    ]
    n, s, e = stats["streak"]
    cols.append((str(n), "Longest streak", f"days · {fmt_day(s)} – {fmt_day(e)}, {e.year}" if s else "days"))
    cw = (W - 48) / 4
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
             f'aria-label="GitHub activity statistics">',
             '<defs><linearGradient id="n" x1="0" y1="0" x2="1" y2="1">'
             '<stop offset="0" stop-color="#79c0ff"/><stop offset="1" stop-color="#d2a8ff"/></linearGradient></defs>',
             f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="14" fill="#0d1117" stroke="#30363d"/>']
    for i, (big, label, sub) in enumerate(cols):
        cx = 24 + cw * i + cw / 2
        parts.append(f'<text x="{cx:.1f}" y="76" text-anchor="middle" font-family="{SANS}" font-size="40" '
                     f'font-weight="800" fill="url(#n)">{escape(big)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="102" text-anchor="middle" font-family="{SANS}" font-size="14" '
                     f'font-weight="600" fill="#e6edf3">{escape(label)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="122" text-anchor="middle" font-family="{SANS}" font-size="12" '
                     f'fill="#8b949e">{escape(sub)}</text>')
        if i:
            x = 24 + cw * i
            parts.append(f'<line x1="{x:.1f}" y1="38" x2="{x:.1f}" y2="124" stroke="#30363d"/>')
    parts.append(f'<text x="{W-20}" y="{H-12}" text-anchor="end" font-family="{SANS}" font-size="10" '
                 f'fill="#6e7681">live data from GitHub · refreshed daily · {today.isoformat()}</text></svg>')
    return "\n".join(parts)


def languages_svg(lang_bytes, repo_counts, n_repos):
    if lang_bytes:
        data, subtitle = lang_bytes, f"by code size across {n_repos} public repositories"
    else:
        data, subtitle = repo_counts, f"by number of repositories ({n_repos} public)"
    items = [(k, v) for k, v in data.most_common() if k not in EXCLUDED_LANGS]
    top, rest = items[:6], items[6:]
    if rest:
        top.append(("Other", sum(v for _, v in rest)))
    total = sum(v for _, v in top) or 1
    W, H = 900, 176
    barx, bary, barw, barh = 24, 54, W - 48, 14
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
             f'aria-label="Most used languages">',
             f'<defs><clipPath id="c"><rect x="{barx}" y="{bary}" width="{barw}" height="{barh}" rx="7"/></clipPath></defs>',
             f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="14" fill="#0d1117" stroke="#30363d"/>',
             f'<text x="24" y="34" font-family="{SANS}" font-size="15" font-weight="700" fill="#e6edf3">Most used languages</text>',
             f'<text x="{W-24}" y="34" text-anchor="end" font-family="{SANS}" font-size="12" fill="#8b949e">{escape(subtitle)}</text>',
             '<g clip-path="url(#c)">']
    x = barx
    for name, v in top:
        w = barw * v / total
        parts.append(f'<rect x="{x:.2f}" y="{bary}" width="{w+0.5:.2f}" height="{barh}" '
                     f'fill="{LANG_COLORS.get(name, "#8b949e")}"/>')
        x += w
    parts.append("</g>")
    colw = (W - 48) / 3
    for i, (name, v) in enumerate(top):
        cx, cy = 24 + colw * (i % 3), 98 + 30 * (i // 3)
        parts.append(f'<circle cx="{cx+6:.1f}" cy="{cy-4}" r="6" fill="{LANG_COLORS.get(name, "#8b949e")}"/>')
        parts.append(f'<text x="{cx+20:.1f}" y="{cy}" font-family="{SANS}" font-size="13.5" fill="#e6edf3">'
                     f'<tspan font-weight="600">{escape(name)}</tspan>'
                     f'<tspan fill="#8b949e" dx="8">{100*v/total:.1f}%</tspan></text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    today = dt.date.today()
    try:
        repos = get_repos()
        days = get_contribution_days(range(today.year - 4, today.year + 1))
    except Exception as exc:
        print("data fetch failed, keeping existing assets:", exc)
        return 0
    stats = compute(days, today)
    lang_bytes = get_language_bytes(repos)
    repo_counts = Counter(r["language"] for r in repos if r.get("language") and r["language"] not in EXCLUDED_LANGS)
    n_langs = len(lang_bytes) if lang_bytes else len(repo_counts)
    os.makedirs(ASSETS, exist_ok=True)
    open(os.path.join(ASSETS, "stats.svg"), "w", encoding="utf-8").write(stats_svg(stats, len(repos), n_langs, today))
    open(os.path.join(ASSETS, "languages.svg"), "w", encoding="utf-8").write(languages_svg(lang_bytes, repo_counts, len(repos)))
    print("updated:", {k: stats[k] for k in ("total", "last_year")}, "| longest streak:", stats["streak"][0], "| repos:", len(repos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
