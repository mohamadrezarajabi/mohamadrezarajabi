#!/usr/bin/env python3
"""Replace only the language donut in the generated profile-3d SVG.

Aggregates GitHub language byte totals from public repositories owned by OWNER,
including forks. Private repositories are never queried. The 3D grid and radar
chart are left untouched.
"""
import json
import math
import os
import re
import urllib.request

OWNER = "mohamadrezarajabi"
SVG = "profile-3d-contrib/profile-night-rainbow.svg"
COLORS = {
    "HTML": "#e34c26", "CSS": "#563d7c", "JavaScript": "#f1e05a",
    "Python": "#3572A5", "JSON": "#292929", "TypeScript": "#3178c6",
    "Jupyter Notebook": "#da5b0b", "Shell": "#89e051", "C": "#555555",
    "C++": "#f34b7d", "Java": "#b07219", "Go": "#00add8",
    "Rust": "#dea584", "Ruby": "#701516", "PHP": "#4f5d95",
    "Kotlin": "#a97bff", "Swift": "#f05138", "SCSS": "#c6538c",
    "Markdown": "#083fa1", "YAML": "#cb171e",
}
FALLBACK = ["#8b949e", "#a371f7", "#3fb950", "#d29922", "#79c0ff",
            "#ff7b72", "#56d4dd", "#db61a2", "#c9d1d9", "#7ee787"]

def api(url):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-language-chart"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))

def totals_from_public_repositories():
    totals = {}
    page = 1
    while True:
        repos = api(f"https://api.github.com/users/{OWNER}/repos?type=owner&visibility=public&per_page=100&page={page}")
        if not repos:
            break
        for repo in repos:
            if repo.get("owner", {}).get("login", "").lower() != OWNER.lower():
                continue
            # Forks are intentionally included: the user requested them.
            for language, size in api(repo["languages_url"]).items():
                totals[language] = totals.get(language, 0) + int(size)
        if len(repos) < 100:
            break
        page += 1
    return {name: size for name, size in totals.items() if size > 0}

def arc_path(cx, cy, outer, inner, start, end):
    def point(r, a):
        return (cx + r * math.cos(a), cy + r * math.sin(a))
    x1, y1 = point(outer, start)
    x2, y2 = point(outer, end)
    x3, y3 = point(inner, end)
    x4, y4 = point(inner, start)
    large = 1 if end - start > math.pi else 0
    return (f"M{x1:.3f},{y1:.3f} A{outer},{outer} 0 {large},1 {x2:.3f},{y2:.3f} "
            f"L{x3:.3f},{y3:.3f} A{inner},{inner} 0 {large},0 {x4:.3f},{y4:.3f} Z")

def donut_group(totals):
    items = sorted(totals.items(), key=lambda item: (-item[1], item[0].lower()))
    total = sum(v for _, v in items)
    if not items or total <= 0:
        raise RuntimeError("GitHub returned no public language byte totals; refusing to alter the SVG.")
    # Keep the existing donut's position, size, dark background and legend style.
    chunks = ['<g transform="translate(40, 520)">', '<g transform="translate(273, 0)">']
    legend_top = max(25, 130 - len(items) * 16)
    for i, (name, value) in enumerate(items):
        y = legend_top + i * 32
        color = COLORS.get(name, FALLBACK[i % len(FALLBACK)])
        safe = (name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        chunks.append(f'<rect x="0" y="{y}" width="21.67" height="21.67" fill="{color}" class="stroke-bg" stroke-width="1px"/>')
        chunks.append(f'<text dominant-baseline="middle" x="26" y="{y+10.8}" class="fill-fg" font-size="21.67px">{safe}</text>')
    chunks.append('</g><g transform="translate(130, 130)">')
    angle = -math.pi / 2
    for i, (name, value) in enumerate(items):
        sweep = value / total * 2 * math.pi
        # Avoid a zero-length SVG arc for tiny values.
        if sweep <= 0:
            continue
        end = angle + sweep
        color = COLORS.get(name, FALLBACK[i % len(FALLBACK)])
        chunks.append(f'<path d="{arc_path(0, 0, 117, 65, angle, end)}" fill="{color}" class="stroke-bg" stroke-width="2px"><title>{name}: {value:,} bytes ({value/total*100:.1f}%)</title></path>')
        angle = end
    chunks.append('</g></g>')
    return ''.join(chunks)

def main():
    with open(SVG, encoding="utf-8") as file:
        svg = file.read()
    marker = re.compile(r'<g transform="translate\(40, 520\)">.*?</g></g>(?=<g><text)', re.S)
    matches = list(marker.finditer(svg))
    if len(matches) != 1:
        raise RuntimeError(f"Expected exactly one existing language donut, found {len(matches)}; SVG left unchanged.")
    totals = totals_from_public_repositories()
    replacement = donut_group(totals)
    updated = marker.sub(lambda _: replacement, svg, count=1)
    if updated == svg or "<title>" not in replacement:
        raise RuntimeError("SVG replacement validation failed; original SVG left unchanged.")
    # Basic structural guard: the replacement adds exactly one outer group and closes it.
    if replacement.count("<g") != replacement.count("</g>"):
        raise RuntimeError("Generated donut group is not balanced; original SVG left unchanged.")
    with open(SVG, "w", encoding="utf-8") as file:
        file.write(updated)
    print(f"Updated language donut with {len(totals)} languages from public owned repositories (forks included).")
    print("Private repositories were not accessed.")
    for name, size in sorted(totals.items(), key=lambda item: -item[1]):
        print(f"{name}: {size:,} bytes ({size/sum(totals.values())*100:.2f}%)")

if __name__ == "__main__":
    main()
