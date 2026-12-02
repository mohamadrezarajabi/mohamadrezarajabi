#!/usr/bin/env python3
"""Generate a private-safe language donut from GitHub's repository language metadata.

Requirements:
  - Python 3.9+
  - GitHub CLI (gh), authenticated with an account that can read the owned repos.

This uses only GitHub's /languages metadata endpoint. It never clones repositories
or downloads source files. Private repository source code is not exposed to a
third-party chart service; the generated SVG is committed to this profile repo.
"""

from __future__ import annotations

import html
import json
import math
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

OWNER = "mohamadrezarajabi"
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "language-stats.svg"
README = ROOT / "README.md"

COLORS = {
    "HTML": "#e34c26",
    "CSS": "#663399",
    "JavaScript": "#f1e05a",
    "Python": "#3572A5",
    "JSON": "#292929",
    "TypeScript": "#3178c6",
    "Jupyter Notebook": "#da5b0b",
    "Shell": "#89e051",
    "PowerShell": "#012456",
    "Batchfile": "#c1f12e",
    "C": "#555555",
    "C++": "#f34b7d",
    "C#": "#178600",
    "Java": "#b07219",
    "Go": "#00add8",
    "Rust": "#dea584",
    "Ruby": "#701516",
    "PHP": "#4f5d95",
    "Dart": "#00b4ab",
    "Kotlin": "#a97bff",
    "Swift": "#f05138",
    "Vue": "#41b883",
    "SCSS": "#c6538c",
    "Markdown": "#083fa1",
    "YAML": "#cb171e",
}

FALLBACK_COLORS = [
    "#8b949e", "#a371f7", "#3fb950", "#d29922", "#79c0ff",
    "#ff7b72", "#56d4dd", "#db61a2", "#c9d1d9", "#7ee787",
]


def run_gh(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["gh", *args], check=True, capture_output=True, text=True
        )
    except FileNotFoundError:
        raise SystemExit("GitHub CLI (gh) is not installed. Install it from https://cli.github.com/")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()
        raise SystemExit(f"GitHub CLI request failed: {detail}")
    return result.stdout


def get_owned_repositories() -> list[str]:
    output = run_gh([
        "api", "--paginate",
        f"users/{OWNER}/repos?per_page=100&visibility=all&type=owner",
        "--jq", f'.[] | select(.owner.login == "{OWNER}") | .full_name',
    ])
    return sorted({line.strip() for line in output.splitlines() if line.strip()})


def collect_language_totals(repositories: list[str]) -> dict[str, int]:
    totals: dict[str, int] = {}
    failed: list[str] = []

    for repository in repositories:
        try:
            raw = run_gh(["api", f"repos/{repository}/languages"])
            language_bytes = json.loads(raw)
        except (SystemExit, json.JSONDecodeError) as exc:
            failed.append(f"{repository}: {exc}")
            continue

        for language, byte_count in language_bytes.items():
            totals[language] = totals.get(language, 0) + int(byte_count)

    if failed:
        print("Some repositories could not be read:", file=sys.stderr)
        for item in failed:
            print(f"  - {item}", file=sys.stderr)

    return totals


def color_for(language: str, index: int) -> str:
    if language in COLORS:
        return COLORS[language]
    return FALLBACK_COLORS[index % len(FALLBACK_COLORS)]


def render_svg(totals: dict[str, int], repository_count: int) -> str:
    entries = sorted(
        ((name, count) for name, count in totals.items() if count > 0),
        key=lambda item: (-item[1], item[0].lower()),
    )
    total_bytes = sum(count for _, count in entries)

    width = 520
    row_height = 27
    chart_height = max(220, 48 + len(entries) * row_height)
    height = chart_height
    cx, cy = 125, chart_height / 2
    radius = 78
    stroke = 34
    circumference = 2 * math.pi * radius

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        '<title>Programming languages across owned GitHub repositories</title>',
        f'<desc>Language byte totals from {repository_count} repositories, including forks and private repositories. Source files are not downloaded.</desc>',
        '<rect width="100%" height="100%" rx="8" fill="#01010d"/>',
    ]

    if total_bytes == 0:
        parts.append(
            f'<text x="{cx}" y="{cy}" fill="#c9d1d9" text-anchor="middle" font-family="Arial,sans-serif" font-size="13">No language data</text>'
        )
    else:
        offset = 0.0
        for index, (language, count) in enumerate(entries):
            fraction = count / total_bytes
            dash = fraction * circumference
            color = color_for(language, index)
            parts.append(
                f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" '
                f'stroke="{color}" stroke-width="{stroke}" '
                f'stroke-dasharray="{dash:.3f} {circumference - dash:.3f}" '
                f'stroke-dashoffset="{-offset:.3f}" transform="rotate(-90 {cx} {cy})"/>'
            )
            offset += dash

        legend_x = 286
        legend_y = max(35, (height - len(entries) * row_height) / 2 + 11)
        for index, (language, count) in enumerate(entries):
            y = legend_y + index * row_height
            percentage = count / total_bytes * 100
            color = color_for(language, index)
            label = html.escape(language)
            parts.extend([
                f'<rect x="{legend_x}" y="{y - 11}" width="14" height="14" fill="{color}"/>',
                f'<text x="{legend_x + 22}" y="{y + 1}" fill="#ffffff" font-family="Arial,sans-serif" font-size="14">{label}</text>',
                f'<text x="{width - 18}" y="{y + 1}" fill="#c9d1d9" text-anchor="end" font-family="Arial,sans-serif" font-size="13">{percentage:.1f}%</text>',
            ])

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def update_readme() -> None:
    marker_start = "<!-- repository-language-stats:start -->"
    marker_end = "<!-- repository-language-stats:end -->"
    block = (
        f"{marker_start}\n"
        "![Repository language breakdown](./language-stats.svg)\n"
        f"{marker_end}"
    )

    content = README.read_text(encoding="utf-8")
    if marker_start in content and marker_end in content:
        before, remainder = content.split(marker_start, 1)
        _, after = remainder.split(marker_end, 1)
        content = before.rstrip() + "\n\n" + block + after
    elif "## 📊 GitHub Stats" in content:
        content = content.replace(
            "## 📊 GitHub Stats",
            "## 📊 GitHub Stats\n\n" + block,
            1,
        )
    else:
        content = content.rstrip() + "\n\n## 📊 Repository Languages\n\n" + block + "\n"

    README.write_text(content, encoding="utf-8")


def main() -> None:
    if shutil.which("gh") is None:
        raise SystemExit("GitHub CLI (gh) is required. Install it from https://cli.github.com/")
    run_gh(["auth", "status"])

    repositories = get_owned_repositories()
    if not repositories:
        raise SystemExit(f"No repositories were found for {OWNER}.")

    totals = collect_language_totals(repositories)
    if not totals:
        raise SystemExit("No language statistics were returned; existing chart was left unchanged.")

    OUTPUT.write_text(render_svg(totals, len(repositories)), encoding="utf-8")
    update_readme()

    print(f"Updated {OUTPUT.relative_to(ROOT)} using {len(repositories)} repositories.")
    print("Language totals (bytes):")
    for language, count in sorted(totals.items(), key=lambda item: -item[1]):
        print(f"  {language}: {count:,}")


if __name__ == "__main__":
    main()
