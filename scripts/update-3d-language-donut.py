#!/usr/bin/env python3
"""Replace the language donut inside the generated 3D profile SVGs.

The upstream github-profile-3d-contrib action draws a donut that counts
*repositories per primary language*. This script swaps that donut for one built
from GitHub's per-repository language byte totals (``GET /repos/{repo}/languages``),
summed across every public repository owned by OWNER, forks included.

Privacy: only the public repository listing and public language metadata are
requested. No repository is cloned and no source file is downloaded. Private
repositories are never queried (and are not returned by the public listing).

Usage:
    python3 scripts/update-3d-language-donut.py [svg ...]

With no arguments every ``profile-3d-contrib/*.svg`` is patched. An optional
GH_TOKEN / GITHUB_TOKEN raises the API rate limit; it is only sent to
api.github.com.
"""
import glob
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

OWNER = "mohamadrezarajabi"
DEFAULT_GLOB = "profile-3d-contrib/*.svg"
MAX_SLICES = 8  # more languages than this: top (MAX_SLICES - 1) + "Other"
OTHER_COLOR = "#444444"  # same grey the original donut used for "other"

# GitHub Linguist colours (https://github.com/github-linguist/linguist).
COLORS = {
    "HTML": "#e34c26", "CSS": "#663399", "JavaScript": "#f1e05a",
    "Python": "#3572A5", "TypeScript": "#3178c6", "Jupyter Notebook": "#da5b0b",
    "Shell": "#89e051", "PowerShell": "#5391fe", "Batchfile": "#c1f12e",
    "C": "#aaaaaa", "C++": "#f34b7d", "C#": "#178600", "Java": "#b07219",
    "Go": "#00add8", "Rust": "#dea584", "Ruby": "#701516", "PHP": "#4f5d95",
    "Dart": "#00b4ab", "Kotlin": "#a97bff", "Swift": "#f05138",
    "Vue": "#41b883", "SCSS": "#c6538c", "Dockerfile": "#384d54",
    "Markdown": "#4a90d9", "YAML": "#cb171e", "JSON": "#8b949e",
}
FALLBACK = ["#a371f7", "#3fb950", "#d29922", "#79c0ff",
            "#ff7b72", "#56d4dd", "#db61a2", "#7ee787"]

# The donut block emitted by the upstream action: an outer <g> at (40, 520)
# that is always followed by the contributions summary <g><text ...>.
DONUT_RE = re.compile(
    r'<g transform="translate\(40, 520\)">.*?</g></g>(?=<g><text)', re.S)


# --------------------------------------------------------------------------
# GitHub API
# --------------------------------------------------------------------------
def api(url, retries=3):
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "profile-language-donut"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # 4xx other than rate limiting will not get better by retrying.
            if exc.code < 500 and exc.code not in (403, 429):
                raise
            if attempt == retries:
                raise
        except urllib.error.URLError:
            if attempt == retries:
                raise
        time.sleep(2 * attempt)


def public_owned_repositories(fetch=api, owner=OWNER):
    """Public repositories owned by `owner`, forks included."""
    repos, page = [], 1
    while True:
        batch = fetch(f"https://api.github.com/users/{owner}/repos"
                      f"?type=owner&per_page=100&page={page}")
        repos.extend(r for r in batch
                     if r.get("owner", {}).get("login", "").lower() == owner.lower()
                     and not r.get("private"))
        if len(batch) < 100:
            return repos
        page += 1


def aggregate_languages(fetch=api, owner=OWNER):
    """Return (byte totals per language, repos counted, repos skipped)."""
    totals, counted, skipped = {}, [], []
    for repo in public_owned_repositories(fetch, owner):
        try:
            langs = fetch(repo["languages_url"])
        except urllib.error.HTTPError as exc:
            print(f"::warning::Skipping {repo['full_name']}: HTTP {exc.code}")
            skipped.append(repo["full_name"])
            continue
        counted.append(repo["full_name"])
        for name, size in langs.items():  # every reported language, not just primary
            totals[name] = totals.get(name, 0) + int(size)
    totals = {k: v for k, v in totals.items() if v > 0}
    return totals, counted, skipped


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------
def luminance(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def color_for(name, index):
    color = COLORS.get(name, FALLBACK[index % len(FALLBACK)])
    # The profile background is near-black; keep every slice visible.
    return color if luminance(color) > 0.12 else "#8b949e"


def build_slices(totals):
    items = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    grand = sum(v for _, v in items)
    merged = len(items) > MAX_SLICES
    if merged:
        head, rest = items[:MAX_SLICES - 1], items[MAX_SLICES - 1:]
        items = head + [(f"Other ({len(rest)})", sum(v for _, v in rest))]
    slices = []
    for i, (name, value) in enumerate(items):
        is_other = merged and i == len(items) - 1
        slices.append({"name": name, "bytes": value, "pct": value / grand * 100,
                       "color": OTHER_COLOR if is_other else color_for(name, i)})
    return slices


def pct_label(pct):
    return "<0.1%" if pct < 0.05 else f"{pct:.1f}%"


def fade_in(index, count):
    """Staggered fade-in matching the upstream donut's animation style."""
    steps = count + 6
    values = ";".join(f"{max(0.0, min(1.0, (k - index) * 0.2)):g}" for k in range(steps))
    return (f'<animate attributeName="fill-opacity" values="{values}" '
            f'dur="3s" repeatCount="1"></animate>')


def arc_path(outer, inner, start, end):
    def pt(r, a):
        return r * math.cos(a), r * math.sin(a)
    x1, y1 = pt(outer, start)
    x2, y2 = pt(outer, end)
    x3, y3 = pt(inner, end)
    x4, y4 = pt(inner, start)
    large = 1 if end - start > math.pi else 0
    return (f"M{x1:.3f},{y1:.3f}A{outer},{outer},0,{large},1,{x2:.3f},{y2:.3f}"
            f"L{x3:.3f},{y3:.3f}A{inner},{inner},0,{large},0,{x4:.3f},{y4:.3f}Z")


def render_donut(slices):
    n = len(slices)
    row = 30
    top = max(0, 130 - n * row / 2)
    out = ['<g transform="translate(40, 520)">', '<g transform="translate(273, 0)">']
    for i, s in enumerate(slices):
        y = top + i * row
        name = escape(s["name"])
        out.append(f'<rect x="0" y="{y:.1f}" width="20" height="20" fill="{s["color"]}" '
                   f'class="stroke-bg" stroke-width="1px">{fade_in(i, n)}</rect>')
        out.append(f'<text dominant-baseline="middle" x="26" y="{y + 10:.1f}" class="fill-fg" '
                   f'font-size="20px">{name}{fade_in(i, n)}</text>')
        out.append(f'<text dominant-baseline="middle" text-anchor="end" x="250" y="{y + 10:.1f}" '
                   f'class="fill-weak" font-size="18px">{pct_label(s["pct"])}{fade_in(i, n)}</text>')
    out.append('</g><g transform="translate(130, 130)">')
    angle = -math.pi / 2
    for i, s in enumerate(slices):
        sweep = min(s["pct"] / 100 * 2 * math.pi, 2 * math.pi - 1e-4)  # full circle needs a cap
        title = escape(f'{s["name"]}: {s["bytes"]:,} bytes ({pct_label(s["pct"])})')
        out.append(f'<path d="{arc_path(117, 65, angle, angle + sweep)}" style="fill: {s["color"]};" '
                   f'class="stroke-bg" stroke-width="2px"><title>{title}</title>{fade_in(i, n)}</path>')
        angle += sweep
    out.append('</g></g>')
    return "".join(out)


def patch_svg(svg_text, donut):
    if len(DONUT_RE.findall(svg_text)) != 1:
        raise RuntimeError("expected exactly one language donut block")
    patched = DONUT_RE.sub(lambda _: donut, svg_text, count=1)
    if donut.count("<g") != donut.count("</g>"):
        raise RuntimeError("generated donut markup is unbalanced")
    return patched


# --------------------------------------------------------------------------
def main(argv):
    files = argv[1:] or sorted(glob.glob(DEFAULT_GLOB))
    if not files:
        print(f"::error::No SVG files match {DEFAULT_GLOB}")
        return 1
    totals, counted, skipped = aggregate_languages()
    if not totals:
        print("::error::GitHub returned no public language data; SVGs left unchanged.")
        return 1
    slices = build_slices(totals)
    donut = render_donut(slices)
    for path in files:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        try:
            patched = patch_svg(text, donut)
        except RuntimeError as exc:
            print(f"::error file={path}::{exc}; file left unchanged.")
            return 1
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(patched)
        print(f"patched {path}")
    print(f"{len(counted)} public repositories counted (forks included), "
          f"{len(skipped)} skipped. Private repositories were not accessed.")
    for s in slices:
        print(f"  {s['name']:<18} {s['bytes']:>9,} bytes  {pct_label(s['pct'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
