#!/usr/bin/env python3
"""Build a donut chart from owned public repositories plus optional private totals.

Public repository language metadata is read through GitHub CLI. Private repositories
are NOT queried or accessed. To include their contribution, add manually copied
language byte totals to private-language-totals.json (see LANGUAGE_STATS.md).
No repository is cloned and no source file is downloaded.
"""

import html
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

OWNER = "mohamadrezarajabi"
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "language-stats.svg"
PRIVATE_TOTALS = ROOT / "private-language-totals.json"

COLORS = {
    "HTML": "#e34c26", "CSS": "#663399", "JavaScript": "#f1e05a",
    "Python": "#3572A5", "JSON": "#292929", "TypeScript": "#3178c6",
    "Jupyter Notebook": "#da5b0b", "Shell": "#89e051",
    "PowerShell": "#012456", "Batchfile": "#c1f12e", "C": "#555555",
    "C++": "#f34b7d", "C#": "#178600", "Java": "#b07219",
    "Go": "#00add8", "Rust": "#dea584", "Ruby": "#701516",
    "PHP": "#4f5d95", "Dart": "#00b4ab", "Kotlin": "#a97bff",
    "Swift": "#f05138", "Vue": "#41b883", "SCSS": "#c6538c",
    "Markdown": "#083fa1", "YAML": "#cb171e",
}
FALLBACK = ["#8b949e", "#a371f7", "#3fb950", "#d29922", "#79c0ff",
            "#ff7b72", "#56d4dd", "#db61a2", "#c9d1d9", "#7ee787"]


def gh(args):
    try:
        return subprocess.run(["gh", *args], check=True, capture_output=True,
                              text=True).stdout
    except FileNotFoundError:
        raise SystemExit("Install GitHub CLI: https://cli.github.com/")
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or exc.stdout or str(exc)).strip())


def public_owned_repositories():
    raw = gh(["api", "--paginate",
              f"users/{OWNER}/repos?per_page=100&type=owner&visibility=public"])
    pages = []
    # gh --paginate emits concatenated JSON arrays; parse the standard output.
    decoder = json.JSONDecoder()
    pos = 0
    while pos < len(raw):
        while pos < len(raw) and raw[pos].isspace():
            pos += 1
        if pos >= len(raw):
            break
        value, pos = decoder.raw_decode(raw, pos)
        pages.extend(value if isinstance(value, list) else [value])
    return [repo["full_name"] for repo in pages
            if repo.get("owner", {}).get("login", "").lower() == OWNER.lower()]


def aggregate():
    totals = {}
    repos = public_owned_repositories()
    for repo in repos:
        data = json.loads(gh(["api", f"repos/{repo}/languages"]))
        for language, size in data.items():
            totals[language] = totals.get(language, 0) + int(size)

    if PRIVATE_TOTALS.exists():
        private = json.loads(PRIVATE_TOTALS.read_text(encoding="utf-8"))
        for language, size in private.items():
            if not isinstance(size, (int, float)) or size < 0:
                raise SystemExit(f"Invalid byte total for {language!r} in private-language-totals.json")
            totals[language] = totals.get(language, 0) + int(size)
    return totals, len(repos)


def render(totals, repo_count):
    items = sorted(((k, v) for k, v in totals.items() if v > 0),
                   key=lambda item: (-item[1], item[0].lower()))
    total = sum(v for _, v in items)
    width, row, cx, cy, radius, stroke = 520, 27, 82, 110, 67, 30
    height = max(220, 48 + len(items) * row)
    circumference = 2 * math.pi * radius
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        '<title>Programming languages across GitHub repositories</title>',
        f'<desc>Language byte totals from {repo_count} owned public repositories and optional manually entered private totals.</desc>',
        '<rect width="100%" height="100%" fill="#01010d"/>'
    ]
    offset = 0
    if total:
        for i, (name, value) in enumerate(items):
            dash = value / total * circumference
            color = COLORS.get(name, FALLBACK[i % len(FALLBACK)])
            out.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="{color}" stroke-width="{stroke}" stroke-dasharray="{dash:.3f} {circumference-dash:.3f}" stroke-dashoffset="{-offset:.3f}" transform="rotate(-90 {cx} {cy})"/>')
            offset += dash
        legend_y = max(30, (height - len(items) * row) / 2 + 11)
        for i, (name, value) in enumerate(items):
            y = legend_y + i * row
            color = COLORS.get(name, FALLBACK[i % len(FALLBACK)])
            out.append(f'<rect x="190" y="{y-11}" width="14" height="14" fill="{color}"/>')
            out.append(f'<text x="212" y="{y+1}" fill="#ffffff" font-family="Arial,sans-serif" font-size="14">{html.escape(name)}</text>')
            out.append(f'<text x="500" y="{y+1}" fill="#c9d1d9" text-anchor="end" font-family="Arial,sans-serif" font-size="13">{value/total*100:.1f}%</text>')
    else:
        out.append('<text x="260" y="115" fill="#ffffff" text-anchor="middle" font-family="Arial,sans-serif">No language totals yet</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    if shutil.which("gh") is None:
        raise SystemExit("GitHub CLI (gh) is required.")
    gh(["auth", "status"])
    totals, count = aggregate()
    if not totals:
        raise SystemExit("No language totals returned; no chart written.")
    OUTPUT.write_text(render(totals, count), encoding="utf-8")
    print(f"Generated {OUTPUT.name} from {count} public repositories.")
    print("Private repositories were not accessed.")
    for name, value in sorted(totals.items(), key=lambda item: -item[1]):
        print(f"{name}: {value:,} bytes")


if __name__ == "__main__":
    main()
